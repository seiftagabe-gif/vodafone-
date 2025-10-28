import requests
import json
import time
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time as dt_time
import os
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
import asyncio
import logging

# Fix Unicode encoding for Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except:
        pass

# إعدادات التسجيل
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# توكن البوت
BOT_TOKEN = "8359590101:AAF8BRRjWa5XGcX2YxbeVIgZGeUYrZ-9qYg"

# قائمة المستخدمين المسموح لهم
ALLOWED_USERS = {}
ADMINS = [1930727059]  # آيديك

# حالة المستخدمين
user_sessions = {}

class UserSession:
    def __init__(self):
        self.families = {}
        self.is_admin = False
        self.current_operation = None
        self.data_step = 0
        self.waiting_for_input = False
        self.temp_data = {}

class FamilySession:
    def __init__(self, number_owner, password_owner, frist_number, number_2, password_number_2):
        self.number_owner = number_owner
        self.password_owner = password_owner
        self.frist_number = frist_number
        self.number_2 = number_2
        self.password_number_2 = password_number_2
        self.is_running = False
        self.counter = 1
        self.successful_cycles = 0
        self.failed_cycles = 0
        self.flex_balance = 0
        self.rate_limit_count = 0
        self.last_cycle_time = None
        self.message_id = None

async def check_access(update: Update):
    """التحقق من صلاحية المستخدم"""
    user_id = update.effective_user.id
    if user_id not in ALLOWED_USERS and user_id not in ADMINS:
        await update.message.reply_text("❌ غير مسموح لك باستخدام البوت")
        return False
    return True

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """بدء البوت وعرض القائمة الرئيسية"""
    if not await check_access(update):
        return
    
    user_id = update.effective_user.id
    if user_id not in user_sessions:
        user_sessions[user_id] = UserSession()
    
    user_sessions[user_id].is_admin = (user_id in ADMINS)
    
    keyboard = [
        [InlineKeyboardButton("📝 إضافة عيلة جديدة", callback_data="add_family")],
        [InlineKeyboardButton("📊 عرض العيالات", callback_data="show_families")],
    ]
    
    if user_sessions[user_id].is_admin:
        keyboard.append([InlineKeyboardButton("👥 إدارة المستخدمين", callback_data="manage_users")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    welcome_text = """
🕌 *بوت فودافون فليكس* 🕌
ﷺ صلي علي سيدنا محمد ﷺ
─────────────────
"""
    
    await update.message.reply_text(welcome_text, reply_markup=reply_markup, parse_mode='Markdown')

async def add_user_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """إضافة مستخدم جديد"""
    user_id = update.effective_user.id
    if user_id not in ADMINS:
        await update.message.reply_text("❌ هذا الأمر للمشرفين فقط")
        return
    
    if not context.args:
        await update.message.reply_text("❌ Usage: /add_user <user_id>")
        return
    
    try:
        new_user_id = int(context.args[0])
        ALLOWED_USERS[new_user_id] = {
            "username": update.effective_user.username or "Unknown",
            "cycles": 0,
            "added_by": user_id,
            "added_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        await update.message.reply_text(f"✅ تم إضافة المستخدم {new_user_id}")
    except ValueError:
        await update.message.reply_text("❌ User ID must be a number")

async def ban_user_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """حظر مستخدم"""
    user_id = update.effective_user.id
    if user_id not in ADMINS:
        await update.message.reply_text("❌ هذا الأمر للمشرفين فقط")
        return
    
    if not context.args:
        await update.message.reply_text("❌ Usage: /ban_user <user_id>")
        return
    
    try:
        ban_user_id = int(context.args[0])
        if ban_user_id in ALLOWED_USERS:
            del ALLOWED_USERS[ban_user_id]
            if ban_user_id in user_sessions:
                for family in user_sessions[ban_user_id].families.values():
                    family.is_running = False
            await update.message.reply_text(f"✅ تم حظر المستخدم {ban_user_id}")
        else:
            await update.message.reply_text("❌ المستخدم غير موجود في القائمة")
    except ValueError:
        await update.message.reply_text("❌ User ID must be a number")

async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """عرض المستخدمين"""
    user_id = update.effective_user.id
    if user_id not in ADMINS:
        await update.message.reply_text("❌ هذا الأمر للمشرفين فقط")
        return
    
    if not ALLOWED_USERS:
        await update.message.reply_text("📝 لا يوجد مستخدمين مضافين")
        return
    
    users_text = "👥 *المستخدمين المسموح لهم:*\n─────────────────\n"
    for uid, info in ALLOWED_USERS.items():
        users_text += f"• ID: `{uid}`\n  👤: {info['username']}\n  📅: {info['added_date']}\n\n"
    
    await update.message.reply_text(users_text, parse_mode='Markdown')

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة الأزرار"""
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    
    if user_id not in ALLOWED_USERS and user_id not in ADMINS:
        await query.edit_message_text("❌ غير مسموح لك باستخدام البوت")
        return
    
    if user_id not in user_sessions:
        user_sessions[user_id] = UserSession()
    
    session = user_sessions[user_id]
    
    if query.data == "add_family":
        await add_family_handler(query, context, session)
    elif query.data == "show_families":
        await show_families_handler(query, context, session)
    elif query.data == "manage_users":
        await manage_users_handler(query, context, session)
    elif query.data.startswith("family_"):
        await family_control_handler(query, context, session)
    elif query.data.startswith("start_"):
        await start_family_handler(query, context, session)
    elif query.data.startswith("stop_"):
        await stop_family_handler(query, context, session)
    elif query.data.startswith("delete_"):
        await delete_family_handler(query, context, session)
    elif query.data == "back_to_main":
        await start_from_query(query, context)

async def start_from_query(query, context):
    """بدء من استعلام"""
    user_id = query.from_user.id
    if user_id not in user_sessions:
        user_sessions[user_id] = UserSession()
    
    session = user_sessions[user_id]
    session.is_admin = (user_id in ADMINS)
    
    keyboard = [
        [InlineKeyboardButton("📝 إضافة عيلة جديدة", callback_data="add_family")],
        [InlineKeyboardButton("📊 عرض العيالات", callback_data="show_families")],
    ]
    
    if session.is_admin:
        keyboard.append([InlineKeyboardButton("👥 إدارة المستخدمين", callback_data="manage_users")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    welcome_text = """
🕌 *بوت فودافون فليكس* 🕌
ﷺ صلي علي سيدنا محمد ﷺ
─────────────────
"""
    
    await query.edit_message_text(welcome_text, reply_markup=reply_markup, parse_mode='Markdown')

async def add_family_handler(query, context, session):
    """إضافة عيلة جديدة"""
    session.current_operation = "add_family"
    session.data_step = 1
    session.temp_data = {}
    session.waiting_for_input = True
    
    text = """
📝 *إضافة عيلة جديدة*
─────────────────
أدخل البيانات بالترتيب:

1. *👑 رقم المالك* (الرئيسي)
2. *🔐 كلمة سر المالك*
3. *📱 الرقم الثابت*
4. *📲 الرقم الطاير* 
5. *🔑 كلمة سر الطاير*

*الآن أدخل رقم المالك:*
"""
    
    keyboard = [[InlineKeyboardButton("🔙 رجوع", callback_data="back_to_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode='Markdown')

async def show_families_handler(query, context, session):
    """عرض جميع العيالات"""
    if not session.families:
        text = "📭 *لا توجد عيالات مضافة*"
        keyboard = [[InlineKeyboardButton("📝 إضافة عيلة جديدة", callback_data="add_family")],
                   [InlineKeyboardButton("🔙 رجوع", callback_data="back_to_main")]]
    else:
        text = "👨‍👩‍👧‍👦 *عيالاتك*\n─────────────────\n"
        for family_id, family in session.families.items():
            status = "🟢 نشط" if family.is_running else "🔴 متوقف"
            text += f"*العيلة {family_id}:*\n"
            text += f"• 👑: `{family.number_owner}`\n"
            text += f"• ✅: {family.successful_cycles} دورة\n"
            text += f"• ❌: {family.failed_cycles} دورة\n"
            text += f"• 💰: {family.flex_balance:,} فليكس\n"
            text += f"• {status}\n"
            text += "─────────────────\n"
        
        keyboard = []
        for family_id in session.families.keys():
            keyboard.append([InlineKeyboardButton(f"🎛️ التحكم في العيلة {family_id}", callback_data=f"family_{family_id}")])
        keyboard.append([InlineKeyboardButton("📝 إضافة عيلة جديدة", callback_data="add_family")])
        keyboard.append([InlineKeyboardButton("🔙 رجوع", callback_data="back_to_main")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode='Markdown')

async def family_control_handler(query, context, session):
    """التحكم في عيلة محددة"""
    family_id = int(query.data.split("_")[1])
    family = session.families.get(family_id)
    
    if not family:
        await query.edit_message_text("❌ العيلة غير موجودة")
        return
    
    status = "🟢 نشط" if family.is_running else "🔴 متوقف"
    
    text = f"""
🔄 *العيلة {family_id}*
─────────────────
• 👑 المالك: `{family.number_owner}`
• ✅ الناجحة: {family.successful_cycles} دورة  
• ❌ الفاشلة: {family.failed_cycles} دورة
• 💰 الفلكسات: {family.flex_balance:,}
• {status}
─────────────────
"""
    
    keyboard = []
    if family.is_running:
        keyboard.append([InlineKeyboardButton("⏸️ إيقاف مؤقت", callback_data=f"stop_{family_id}")])
    else:
        keyboard.append([InlineKeyboardButton("▶️ تشغيل", callback_data=f"start_{family_id}")])
    
    keyboard.append([InlineKeyboardButton("🗑️ حذف العيلة", callback_data=f"delete_{family_id}")])
    keyboard.append([InlineKeyboardButton("🔙 رجوع للعيالات", callback_data="show_families")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode='Markdown')

async def start_family_handler(query, context, session):
    """بدء تشغيل عيلة"""
    family_id = int(query.data.split("_")[1])
    family = session.families.get(family_id)
    
    if not family:
        await query.edit_message_text("❌ العيلة غير موجودة")
        return
    
    family.is_running = True
    await query.edit_message_text(f"✅ *تم تشغيل العيلة {family_id}*")
    
    # بدء التشغيل في thread منفصل
    threading.Thread(target=run_family_operation, args=(family, context, query.from_user.id, family_id)).start()

async def stop_family_handler(query, context, session):
    """إيقاف عيلة"""
    family_id = int(query.data.split("_")[1])
    family = session.families.get(family_id)
    
    if not family:
        await query.edit_message_text("❌ العيلة غير موجودة")
        return
    
    family.is_running = False
    await query.edit_message_text(f"⏸️ *تم إيقاف العيلة {family_id}*")

async def delete_family_handler(query, context, session):
    """حذف عيلة"""
    family_id = int(query.data.split("_")[1])
    family = session.families.get(family_id)
    
    if not family:
        await query.edit_message_text("❌ العيلة غير موجودة")
        return
    
    family.is_running = False
    del session.families[family_id]
    await query.edit_message_text(f"🗑️ *تم حذف العيلة {family_id}*")

async def manage_users_handler(query, context, session):
    """إدارة المستخدمين"""
    if not session.is_admin:
        await query.edit_message_text("❌ غير مسموح لك بالوصول")
        return
    
    text = "👥 *إدارة المستخدمين*\n─────────────────\n"
    text += f"• عدد المستخدمين: {len(ALLOWED_USERS)}\n"
    text += "─────────────────\n"
    text += "استخدم الأوامر:\n"
    text += "• `/add_user 123456789` - إضافة مستخدم\n"
    text += "• `/ban_user 123456789` - حظر مستخدم\n" 
    text += "• `/users` - عرض المستخدمين"
    
    keyboard = [[InlineKeyboardButton("🔙 رجوع", callback_data="back_to_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(text, reply_markup=reply_markup, parse_mode='Markdown')

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """معالجة الرسائل النصية"""
    if not await check_access(update):
        return
    
    user_id = update.effective_user.id
    message_text = update.message.text
    
    if user_id not in user_sessions:
        user_sessions[user_id] = UserSession()
    
    session = user_sessions[user_id]
    
    if session.waiting_for_input and session.current_operation == "add_family":
        await process_data_input(update, context, session, message_text)
    else:
        await update.message.reply_text("❌ لا يوجد عملية إدخال بيانات نشطة. استخدم /start للبدء")

async def process_data_input(update: Update, context: ContextTypes.DEFAULT_TYPE, session: UserSession, message_text: str):
    """معالجة إدخال البيانات خطوة بخطوة"""
    try:
        if session.data_step == 1:  # رقم المالك
            session.temp_data['number_owner'] = message_text
            session.data_step = 2
            await update.message.reply_text("🔐 *الآن أدخل كلمة سر المالك:*", parse_mode='Markdown')
            
        elif session.data_step == 2:  # كلمة سر المالك
            session.temp_data['password_owner'] = message_text
            session.data_step = 3
            await update.message.reply_text("📱 *الآن أدخل الرقم الثابت:*", parse_mode='Markdown')
            
        elif session.data_step == 3:  # الرقم الثابت
            session.temp_data['frist_number'] = message_text
            session.data_step = 4
            await update.message.reply_text("📲 *الآن أدخل الرقم الطاير:*", parse_mode='Markdown')
            
        elif session.data_step == 4:  # الرقم الطاير
            session.temp_data['number_2'] = message_text
            session.data_step = 5
            await update.message.reply_text("🔑 *الآن أدخل كلمة سر الطاير:*", parse_mode='Markdown')
            
        elif session.data_step == 5:  # كلمة سر الطاير
            session.temp_data['password_number_2'] = message_text
            session.waiting_for_input = False
            session.data_step = 0
            
            # حفظ العيلة الجديدة
            family_id = len(session.families) + 1
            session.families[family_id] = FamilySession(
                session.temp_data['number_owner'],
                session.temp_data['password_owner'],
                session.temp_data['frist_number'],
                session.temp_data['number_2'],
                session.temp_data['password_number_2']
            )
            
            # تأكيد حفظ البيانات
            summary_text = f"""
✅ *تم إضافة العيلة {family_id} بنجاح!*

📋 *بيانات العيلة:*
• 👑 المالك: `{session.temp_data['number_owner']}`
• 📱 الثابت: `{session.temp_data['frist_number']}`
• 📲 الطاير: `{session.temp_data['number_2']}`

يمكنك الآن بدء التشغيل 🚀
"""
            keyboard = [
                [InlineKeyboardButton("▶️ تشغيل العيلة", callback_data=f"start_{family_id}")],
                [InlineKeyboardButton("📊 عرض العيالات", callback_data="show_families")],
                [InlineKeyboardButton("🔙 رجوع", callback_data="back_to_main")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(summary_text, reply_markup=reply_markup, parse_mode='Markdown')
            
    except Exception as e:
        await update.message.reply_text(f"❌ حدث خطأ أثناء حفظ البيانات: {str(e)}")
        session.waiting_for_input = False
        session.data_step = 0

# الدوال الأصلية للفودافون
def login_request(number_owner, password_owner, show_message=True):
    """تسجيل الدخول"""
    try:
        url = "https://mobile.vodafone.com.eg/auth/realms/vf-realm/protocol/openid-connect/token"
        payload = {
            'grant_type': "password",
            'username': number_owner,
            'password': password_owner,
            'client_secret': "95fd95fb-7489-4958-8ae6-d31a525cd20a",
            'client_id': "ana-vodafone-app"
        }
        headers = {
            'User-Agent': "okhttp/4.11.0",
            'Accept': "application/json, text/plain, */*",
            'Accept-Encoding': "gzip",
            'silentLogin': "false",
            'x-agent-operatingsystem': "13",
            'clientId': "AnaVodafoneAndroid",
            'Accept-Language': "ar",
            'x-agent-device': "Xiaomi M2101K7BG",
            'x-agent-version': "2024.11.2",
            'x-agent-build': "944",
            'digitalId': "24XDJP9X62I5I"
        }

        response = requests.post(url, data=payload, headers=headers, timeout=10)
        
        if response.status_code != 200:
            return None

        data = response.json()
        TOKEN = data.get("access_token")
        return TOKEN

    except Exception as e:
        return None

def flex_balance_request(TOKEN, number_owner):
    """الحصول على رصيد الفلكسات"""
    try:
        url = f"https://web.vodafone.com.eg/services/dxl/usage/usageConsumptionReport?bucket.product.publicIdentifier={number_owner}&@type=aggregated"
        
        headers = {
            'User-Agent': "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Mobile Safari/537.36",
            'Accept': "application/json",
            'Authorization': f"Bearer {TOKEN}",
            'Accept-Language': "AR",
            'msisdn': number_owner,
            'clientId': "WebsiteConsumer",
            'Content-Type': "application/json",
            'Referer': "https://web.vodafone.com.eg/spa/myHome",
        }

        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            for item in data:
                if item.get("@type") == "OTHERS":
                    for bucket in item.get("bucket", []):
                        for product in bucket.get("product", []):
                            if product.get("id") == "Next_Cycle_Quota":
                                bucket_balance = bucket.get("bucketBalance", [])
                                if bucket_balance and len(bucket_balance) > 0:
                                    remaining_value = bucket_balance[0].get("remainingValue", {})
                                    flex_count = remaining_value.get("amount", 0)
                                    return flex_count
            return 0
        else:
            return 0
    except Exception as e:
        return 0

def change_percentage_10(TOKEN, number_owner, frist_number):
    """تغيير النسبة إلى 10%"""
    try:
        url = "https://mobile.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"

        payload_10 = {
            "category": [{"listHierarchyId": "TemplateID", "value": "47"}],
            "createdBy": {"value": "MobileApp"},
            "parts": {
                "characteristicsValue": {
                    "characteristicsValue": [{"characteristicName": "quotaDist1", "type": "percentage", "value": "10"}]
                },
                "member": [
                    {"id": [{"schemeName": "MSISDN", "value": number_owner}], "type": "Owner"},
                    {"id": [{"schemeName": "MSISDN", "value": frist_number}], "type": "Member"}
                ]
            },
            "type": "QuotaRedistribution"
        }

        headers = {
            'User-Agent': "okhttp/4.11.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'Content-Type': "application/json",
            'x-dynatrace': "MT_3_5_1750087222_5-0_a556db1b-4506-43f3-854a-1d2527767923_0_1930_592",
            'Authorization': f"Bearer {TOKEN}",
            'api-version': "v2",
            'x-agent-operatingsystem': "13",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Xiaomi M2101K7BG",
            'x-agent-version': "2024.11.2",
            'x-agent-build': "944",
            'msisdn': number_owner,
            'Accept-Language': "ar"
        }

        response = requests.patch(url, data=json.dumps(payload_10), headers=headers, timeout=10)
        return response.status_code in [200, 201]
            
    except Exception as e:
        return False

def send_invitation(TOKEN, number_owner, number_2):
    """إرسال دعوة للعضو الطاير"""
    try:
        url = "https://mobile.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"

        payload_invite = {
            "category": [
                {"listHierarchyId": "PackageID", "value": "523"},
                {"listHierarchyId": "TemplateID", "value": "47"},
                {"listHierarchyId": "TierID", "value": "523"}
            ],
            "parts": {
                "characteristicsValue": {
                    "characteristicsValue": [
                        {"characteristicName": "quotaDist1", "type": "percentage", "value": "10"}
                    ]
                },
                "member": [
                    {"id": [{"schemeName": "MSISDN", "value": number_owner}], "type": "Owner"},
                    {"id": [{"schemeName": "MSISDN", "value": number_2}], "type": "Member"}
                ]
            },
            "type": "SendInvitation"
        }

        headers = {
            'User-Agent': "okhttp/4.11.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'Content-Type': "application/json",
            'Authorization': f"Bearer {TOKEN}",
            'api-version': "v2",
            'x-agent-operatingsystem': "13",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Xiaomi M2101K7BG",
            'x-agent-version': "2024.11.2",
            'x-agent-build': "944",
            'msisdn': number_owner,
            'Accept-Language': "ar"
        }

        response = requests.post(url, data=json.dumps(payload_invite), headers=headers, timeout=10)
        return response.status_code in [200, 201]
            
    except Exception as e:
        return False

def accept_invitation(TOKEN_2, number_owner, number_2):
    """قبول الدعوة"""
    try:
        url = "https://mobile.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"

        payload_accept = {
            "category": [{"listHierarchyId": "TemplateID", "value": "47"}],
            "name": "FlexFamily",
            "parts": {
                "member": [
                    {"id": [{"schemeName": "MSISDN", "value": number_owner}], "type": "Owner"},
                    {"id": [{"schemeName": "MSISDN", "value": number_2}], "type": "Member"}
                ]
            },
            "type": "AcceptInvitation"
        }

        headers_accept = {
            'User-Agent': "okhttp/4.11.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'Content-Type': "application/json",
            'api_id': "APP",
            'x-dynatrace': "MT_3_5_1750087222_5-0_a556db1b-4506-43f3-854a-1d2527767923_0_1931_483",
            'Authorization': f"Bearer {TOKEN_2}",
            'api-version': "v2",
            'x-agent-operatingsystem': "13",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Xiaomi M2101K7BG",
            'x-agent-version': "2024.11.2",
            'x-agent-build': "944",
            'msisdn': number_2,
            'Accept-Language': "ar"
        }

        response = requests.patch(url, data=json.dumps(payload_accept), headers=headers_accept, timeout=10)
        return response.status_code in [200, 201]
            
    except Exception as e:
        return False

def change_percentage_40(TOKEN, number_owner, frist_number):
    """تغيير النسبة إلى 40%"""
    try:
        url = "https://mobile.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"

        payload_40 = {
            "category": [{"listHierarchyId": "TemplateID", "value": "47"}],
            "createdBy": {"value": "MobileApp"},
            "parts": {
                "characteristicsValue": {
                    "characteristicsValue": [{"characteristicName": "quotaDist1", "type": "percentage", "value": "40"}]
                },
                "member": [
                    {"id": [{"schemeName": "MSISDN", "value": number_owner}], "type": "Owner"},
                    {"id": [{"schemeName": "MSISDN", "value": frist_number}], "type": "Member"}
                ]
            },
            "type": "QuotaRedistribution"
        }

        headers_40 = {
            'User-Agent': "okhttp/4.11.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'Content-Type': "application/json",
            'x-dynatrace': "MT_3_5_1750087222_5-0_a556db1b-4506-43f3-854a-1d2527767923_0_1930_592",
            'Authorization': f"Bearer {TOKEN}",
            'api-version': "v2",
            'x-agent-operatingsystem': "13",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Xiaomi M2101K7BG",
            'x-agent-version': "2024.11.2",
            'x-agent-build': "944",
            'msisdn': number_owner,
            'Accept-Language': "ar"
        }

        response_40 = requests.patch(url, data=json.dumps(payload_40), headers=headers_40, timeout=10)
        return response_40.status_code in [200, 201]
            
    except Exception as e:
        return False

def remove_member(TOKEN, number_owner, number_2):
    """إزالة العضو الطاير"""
    try:
        url = "https://mobile.vodafone.com.eg/services/dxl/cg/customerGroupAPI/customerGroup"

        payload_remove = {
            "category": [{"listHierarchyId": "TemplateID", "value": "47"}],
            "createdBy": {"value": "MobileApp"},
            "parts": {
                "characteristicsValue": {
                    "characteristicsValue": [
                        {"characteristicName": "Disconnect", "value": "0"},
                        {"characteristicName": "LastMemberDeletion", "value": "1"}
                    ]
                },
                "member": [
                    {"id": [{"schemeName": "MSISDN", "value": number_owner}], "type": "Owner"},
                    {"id": [{"schemeName": "MSISDN", "value": number_2}], "type": "Member"}
                ]
            },
            "type": "FamilyRemoveMember"
        }

        headers_remove = {
            'User-Agent': "okhttp/4.11.0",
            'Connection': "Keep-Alive",
            'Accept': "application/json",
            'Accept-Encoding': "gzip",
            'Content-Type': "application/json",
            'Authorization': f"Bearer {TOKEN}",
            'api-version': "v2",
            'x-agent-operatingsystem': "13",
            'clientId': "AnaVodafoneAndroid",
            'x-agent-device': "Xiaomi M2101K7BG",
            'x-agent-version': "2024.11.2",
            'x-agent-build': "944",
            'msisdn': number_owner,
            'Accept-Language': "ar"
        }

        response = requests.patch(url, data=json.dumps(payload_remove), headers=headers_remove, timeout=10)
        return response.status_code in [200, 201]
            
    except Exception as e:
        return False

def retry_operation(operation_func, max_retries=2, *args, **kwargs):
    """إعادة المحاولة"""
    for attempt in range(max_retries + 1):
        try:
            result = operation_func(*args, **kwargs)
            if result:
                return result
        except Exception as e:
            pass
        
        if attempt < max_retries:
            time.sleep(2)
    
    return False

async def send_telegram_message(context, user_id, message):
    """إرسال رسالة إلى المستخدم عبر التليجرام"""
    try:
        await context.bot.send_message(chat_id=user_id, text=message, parse_mode='Markdown')
    except Exception as e:
        print(f"Error sending message: {e}")

def run_family_operation(family, context, user_id, family_id):
    """تشغيل عملية لعيلة محددة"""
    async def async_operation():
        while family.is_running:
            try:
                # بداية الدورة
                start_time = datetime.now().strftime("%H:%M:%S")
                status_message = await context.bot.send_message(
                    user_id, 
                    f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}",
                    parse_mode='Markdown'
                )

                TOKEN = None
                TOKEN_2 = None
                cycle_success = True

                # تحديث الرسالة بنفس الرسالة
                async def update_status(message):
                    try:
                        await context.bot.edit_message_text(
                            chat_id=user_id,
                            message_id=status_message.message_id,
                            text=message,
                            parse_mode='Markdown'
                        )
                    except Exception as e:
                        # لو فشل التعديل، ابعت رسالة جديدة
                        try:
                            new_msg = await context.bot.send_message(user_id, message, parse_mode='Markdown')
                            return new_msg
                        except:
                            pass
                    return status_message

                # الخطوة 1: تسجيل الدخول
                status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n🔸 تسجيل الدخول...")
                TOKEN = retry_operation(login_request, 2, family.number_owner, family.password_owner, True)
                if TOKEN:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح")
                else:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n❌ فشل تسجيل الدخول")
                    cycle_success = False

                # الخطوة 2: تغيير النسبة إلى 10%
                if TOKEN:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n🔸 تغيير النسبة إلى 10%...")
                    if change_percentage_10(TOKEN, family.number_owner, family.frist_number):
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%")
                    else:
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n❌ فشل تغيير النسبة")
                        cycle_success = False

                # الانتظار مع عداد تنازلي كل ثانية في نفس السطر
                if family.is_running:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n\n⏰ انتظار 320 ثانية...")
                    
                    for i in range(320, 0, -1):
                        if not family.is_running:
                            break
                        minutes = i // 60
                        seconds = i % 60
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n\n⏰ انتظار: {minutes:02d}:{seconds:02d}")
                        time.sleep(1)

                if not family.is_running:
                    break

                # الخطوة 3: إرسال الدعوة
                if TOKEN and family.is_running:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n\n🔸 إرسال الدعوة...")
                    TOKEN = retry_operation(login_request, 2, family.number_owner, family.password_owner, False)
                    if TOKEN and send_invitation(TOKEN, family.number_owner, family.number_2):
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة")
                    else:
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n❌ فشل إرسال الدعوة")
                        cycle_success = False

                # الخطوة 4: تسجيل دخول العضو الطاير
                if family.is_running:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n\n🔸 تسجيل دخول العضو الطاير...")
                    try:
                        url = "https://mobile.vodafone.com.eg/auth/realms/vf-realm/protocol/openid-connect/token"
                        payload = {
                            'grant_type': "password",
                            'username': family.number_2,
                            'password': family.password_number_2,
                            'client_secret': "95fd95fb-7489-4958-8ae6-d31a525cd20a",
                            'client_id': "ana-vodafone-app"
                        }
                        headers = {
                            'User-Agent': "okhttp/4.11.0",
                            'Accept': "application/json, text/plain, */*",
                            'Accept-Encoding': "gzip",
                            'silentLogin': "false",
                            'x-agent-operatingsystem': "13",
                            'clientId': "AnaVodafoneAndroid",
                            'Accept-Language': "ar",
                            'x-agent-device': "Xiaomi M2101K7BG",
                            'x-agent-version': "2024.11.2",
                            'x-agent-build': "944",
                            'digitalId': "24XDJP9X62I5I"
                        }
                        response = requests.post(url, data=payload, headers=headers, timeout=10)
                        if response.status_code == 200:
                            data_2 = response.json()
                            TOKEN_2 = data_2.get("access_token")
                            status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير")
                        else:
                            status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n❌ فشل تسجيل دخول العضو الطاير")
                            cycle_success = False
                    except:
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n❌ فشل تسجيل دخول العضو الطاير")
                        cycle_success = False

                # الخطوة 5: التنفيذ المتزامن
                if TOKEN and TOKEN_2 and family.is_running:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n\n🔸 تنفيذ متزامن...")
                    TOKEN = retry_operation(login_request, 2, family.number_owner, family.password_owner, False)
                    
                    if TOKEN and TOKEN_2:
                        change_success = False
                        accept_success = False
                        
                        def send_change():
                            return change_percentage_40(TOKEN, family.number_owner, family.frist_number)
                        
                        def send_accept():
                            return accept_invitation(TOKEN_2, family.number_owner, family.number_2)
                        
                        # التنفيذ المتزامن الحقيقي
                        start_time_sync = time.time()
                        with ThreadPoolExecutor(max_workers=2) as executor:
                            future1 = executor.submit(send_change)
                            future2 = executor.submit(send_accept)
                            change_success = future1.result()
                            accept_success = future2.result()
                        end_time_sync = time.time()
                        
                        # عرض نتيجة كل عملية
                        change_status = "✅" if change_success else "❌"
                        accept_status = "✅" if accept_success else "❌"
                        
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n\n🔸 تنفيذ متزامن:\n{change_status} تغيير النسبة 40%\n{accept_status} قبول الدعوة\n⏱ الوقت: {end_time_sync - start_time_sync:.2f} ثانية")
                        
                        if change_success and accept_success:
                            # انتظار شوية علشان نتأكد من التنفيذ
                            await asyncio.sleep(2)
                            status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n✅ تم التنفيذ المتزامن")
                        else:
                            status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n❌ فشل التنفيذ المتزامن")
                            cycle_success = False

                # الخطوة 6: جلب الرصيد
                if family.is_running:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n✅ تم التنفيذ المتزامن\n\n🔸 جلب الرصيد...")
                    TOKEN = retry_operation(login_request, 2, family.number_owner, family.password_owner, False)
                    if TOKEN:
                        family.flex_balance = flex_balance_request(TOKEN, family.number_owner)
                        status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n✅ تم التنفيذ المتزامن\n✅ تم جلب الرصيد: {family.flex_balance:,} فليكس")

                # الخطوة 7: إزالة العضو مع إعادة المحاولة
                if family.is_running:
                    status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n✅ تم التنفيذ المتزامن\n✅ تم جلب الرصيد: {family.flex_balance:,} فليكس\n\n🔸 إزالة العضو...")
                    
                    member_removed = False
                    removal_attempts = 0
                    
                    while not member_removed and removal_attempts < 3 and family.is_running:
                        TOKEN = retry_operation(login_request, 2, family.number_owner, family.password_owner, False)
                        if TOKEN and remove_member(TOKEN, family.number_owner, family.number_2):
                            member_removed = True
                            status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n✅ تم التنفيذ المتزامن\n✅ تم جلب الرصيد: {family.flex_balance:,} فليكس\n✅ تم إزالة العضو (المحاولة {removal_attempts+1})")
                        else:
                            removal_attempts += 1
                            if removal_attempts < 3:
                                status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n✅ تم التنفيذ المتزامن\n✅ تم جلب الرصيد: {family.flex_balance:,} فليكس\n🔄 إعادة محاولة إزالة العضو ({removal_attempts}/3)")
                                time.sleep(5)
                            else:
                                status_message = await update_status(f"🔹 [{start_time}]\n🔄 بداية الحلقة #{family.counter}\n\n✅ تم تسجيل الدخول بنجاح\n✅ تم تغيير النسبة إلى 10%\n✅ تم الانتظار\n✅ تم إرسال الدعوة\n✅ تم تسجيل دخول العضو الطاير\n✅ تم التنفيذ المتزامن\n✅ تم جلب الرصيد: {family.flex_balance:,} فليكس\n❌ فشل إزالة العضو بعد 3 محاولات")
                                family.is_running = False
                                await send_telegram_message(context, user_id, "🚫 تم إيقاف العيلة بسبب فشل إزالة العضو بعد 3 محاولات")

                # تحديث الإحصائيات
                if cycle_success and member_removed:
                    family.successful_cycles += 1
                else:
                    family.failed_cycles += 1

                family.counter += 1
                family.last_cycle_time = datetime.now()

                # عرض ملخص الحلقة
                end_time = datetime.now().strftime("%H:%M:%S")
                summary_text = f"""
🔹 [{end_time}]
┌─────────────────────────────────────────────────
│      📊ملخص الحلقة للايقاف اضغط هنا /stop      │
├─────────────────────────────────────────────────
│ 🔁 الحلقة:            {family.counter-1}                        
│ ✅ ناجحة:             {family.successful_cycles}                          
│ ❌ فاشلة:             {family.failed_cycles}                          
│ ⏱️ الفليكس المتبقي:  {family.flex_balance:,} GB                  
└─────────────────────────────────────────────────
"""
                await send_telegram_message(context, user_id, summary_text)

                # الانتظار للدورة التالية
                if family.is_running:
                    await send_telegram_message(context, user_id, "⏰ انتظار للدورة التالية: 320 ثانية")
                    for i in range(320, 0, -60):
                        if not family.is_running:
                            break
                        time.sleep(60)

            except Exception as e:
                await send_telegram_message(context, user_id, f"❌ خطأ في الدورة: {str(e)}")
                family.failed_cycles += 1
                family.counter += 1
                time.sleep(10)

    # تشغيل العملية
    asyncio.run(async_operation())

def main():
    """الدالة الرئيسية لتشغيل البوت"""
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding='utf-8')
        except:
            pass
    
    # إنشاء التطبيق
    application = Application.builder().token(BOT_TOKEN).build()
    
    # إضافة handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("add_user", add_user_command))
    application.add_handler(CommandHandler("ban_user", ban_user_command))
    application.add_handler(CommandHandler("users", users_command))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # بدء البوت
    print("🤖 بوت فودافون فليكس يعمل الآن...")
    application.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()