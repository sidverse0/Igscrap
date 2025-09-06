import os
import re
import json
import requests
from instagrapi import Client
from instagrapi.exceptions import LoginRequired, ChallengeRequired
from aiogram import Bot, Dispatcher, types
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.enums import ParseMode
import asyncio
import logging
from typing import Dict, Any

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_TOKEN = '8358971240:AAGUEbhwHE_Y7tiVIHglfDJ3mjRFz_a9_BA'

# Environment variables for security
LOGIN = os.getenv('INSTAGRAM_LOGIN', 'pinki_vermaa099')
PASSW = os.getenv('INSTAGRAM_PASSWORD', 'pinki@123')

# Fixed bot initialization for aiogram 3.7.0+
bot = Bot(token=API_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()

# Store active sessions
active_queries = set()
MAX_QUERY_TIME = 45  # seconds

def is_english(text):
    """Check if text contains only English characters"""
    try:
        text.encode('ascii')
        return True
    except UnicodeEncodeError:
        return False

def has_special_chars(text):
    """Check for special characters in username"""
    # Allow only letters, numbers, dots, and underscores
    return not bool(re.match(r'^[a-zA-Z0-9._]+$', text))

async def get_contact_info_advanced(cl, username):
    """Try multiple methods to extract contact information"""
    contact_info = {}
    
    try:
        # Method 1: Direct profile scraping for business accounts
        user_id = cl.user_id_from_username(username)
        user_info = cl.user_info(user_id)
        
        # Check if it's a business account with contact info
        if hasattr(user_info, 'business_contact_method') and user_info.business_contact_method:
            contact_info['business_contact_method'] = user_info.business_contact_method
        
        # Method 2: Check biography for contact information
        if user_info.biography:
            bio = user_info.biography
            # Look for email patterns
            email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
            emails = re.findall(email_pattern, bio)
            if emails:
                contact_info['emails'] = list(set(emails))
            
            # Look for phone patterns
            phone_pattern = r'(\+?\d{1,3}[-.\s]?)?\(?\d{1,4}\)?[-.\s]?\d{1,4}[-.\s]?\d{1,9}'
            phones = re.findall(phone_pattern, bio)
            if phones:
                contact_info['phones'] = [p[0] if isinstance(p, tuple) else p for p in phones]
        
        # Method 3: Try to access contact details endpoint
        try:
            contact_detail = cl.user_contact_detail(user_id)
            if contact_detail:
                contact_info.update(contact_detail)
        except:
            pass
            
    except Exception as e:
        logger.error(f"Error getting contact info: {e}")
    
    return contact_info

async def get_user_info_with_contacts(username):
    """Get comprehensive user information including contact details"""
    cl = Client()
    try:
        # Setup client to mimic a real device
        cl.setting = {
            "user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Mobile/15E148 Safari/604.1",
            "device_settings": {
                "cpu": "ARM64",
                "manufacturer": "Apple",
                "model": "iPhone12,1",
                "version": "14.0"
            }
        }
        
        # Login to Instagram
        cl.login(LOGIN, PASSW)
        
        # Get user ID
        user_id = cl.user_id_from_username(username)
        
        # Get basic user info
        user_info = cl.user_info(user_id)
        
        # Get contact information using multiple methods
        contact_info = await get_contact_info_advanced(cl, username)
        
        # Get additional data points
        try:
            recent_media = cl.user_medias(user_id, amount=5)
            locations = []
            for media in recent_media:
                if media.location:
                    locations.append(media.location.name)
        except:
            locations = []
        
        # Format the complete response
        result = {
            'success': True,
            'data': {
                'username': user_info.username,
                'full_name': user_info.full_name,
                'is_verified': user_info.is_verified,
                'is_private': user_info.is_private,
                'is_business': getattr(user_info, 'is_business', False),
                'category': getattr(user_info, 'category_name', 'Personal'),
                'biography': user_info.biography,
                'external_url': user_info.external_url,
                'profile_pic_url': user_info.profile_pic_url,
                'follower_count': user_info.follower_count,
                'following_count': user_info.following_count,
                'media_count': user_info.media_count,
                'contact_info': contact_info,
                'frequent_locations': list(set(locations))[:3] if locations else [],
                'timestamp': user_info.pk,
            }
        }
        
        return result
        
    except Exception as e:
        logger.error(f"Instagram API error: {e}")
        return {'success': False, 'error': str(e)}
    finally:
        try:
            cl.logout()
        except:
            pass

def format_contact_info(contact_info):
    """Format contact information for display"""
    if not contact_info:
        return "No contact information available"
    
    formatted = ""
    
    # Email addresses
    if 'emails' in contact_info and contact_info['emails']:
        formatted += f"📧 <b>Emails:</b> {', '.join(contact_info['emails'])}\n"
    
    # Phone numbers
    if 'phones' in contact_info and contact_info['phones']:
        formatted += f"📞 <b>Phones:</b> {', '.join(contact_info['phones'])}\n"
    
    # Business contact method
    if 'business_contact_method' in contact_info and contact_info['business_contact_method']:
        formatted += f"🏢 <b>Business Contact:</b> {contact_info['business_contact_method']}\n"
    
    # Other contact details
    for key, value in contact_info.items():
        if key not in ['emails', 'phones', 'business_contact_method'] and value:
            formatted += f"• <b>{key.replace('_', ' ').title()}:</b> {value}\n"
    
    return formatted if formatted else "No contact information available"

@dp.message(Command("start"))
async def cmd_start(message: Message):
    """Handle /start command"""
    welcome_text = (
        "👋 <b>Instagram Data Extractor Bot</b>\n\n"
        "Send me an Instagram username to get comprehensive information about that account.\n\n"
        "📊 <b>Data I can provide:</b>\n"
        "• Basic profile information\n"
        "• Contact details (email, phone)\n"
        "• Follower/Following statistics\n"
        "• Biography and external links\n"
        "• Account type and category\n\n"
        "⚠️ <i>Note: Some data may not be available for all accounts</i>"
    )
    
    await message.answer(welcome_text)

@dp.message(Command("help"))
async def cmd_help(message: Message):
    """Handle /help command"""
    help_text = (
        "🤖 <b>How to use this bot:</b>\n\n"
        "• Simply send me an Instagram username (without @)\n"
        "• I'll extract all available information about that account\n"
        "• Works best with business accounts that have public contact info\n\n"
        "📝 <b>Examples:</b>\n"
        "<code>instagram</code>\n"
        "<code>cristiano</code>\n\n"
        "⚡ <b>Features:</b>\n"
        "• Contact information extraction\n"
        "• Profile analysis\n"
        "• Statistical data\n"
    )
    
    await message.answer(help_text)

@dp.message()
async def handle_message(message: Message):
    """Handle incoming messages"""
    user_id = message.from_user.id
    username_input = message.text.strip()
    
    # Check if user is already making a query
    if user_id in active_queries:
        await message.answer("⏳ Please wait for your current request to complete...")
        return
    
    # Input validation
    if not username_input:
        await message.answer("Please provide an Instagram username.")
        return
    
    if has_special_chars(username_input):
        await message.answer("❌ Username contains invalid characters. Only letters, numbers, dots, and underscores are allowed.")
        return
    
    if not is_english(username_input):
        await message.answer("❌ Non-English characters detected. Please provide a valid Instagram username.")
        return
    
    if len(username_input) > 30:
        await message.answer("❌ Username is too long. Maximum 30 characters allowed.")
        return
    
    if username_input.lower() == LOGIN.lower():
        await message.answer("🔒 This account cannot be analyzed.")
        return
    
    # Add user to active queries
    active_queries.add(user_id)
    
    # Show typing action
    await bot.send_chat_action(user_id, "typing")
    
    try:
        # Get user info with timeout
        result = await asyncio.wait_for(
            get_user_info_with_contacts(username_input),
            timeout=MAX_QUERY_TIME
        )
        
        if not result['success']:
            error_msg = result['error']
            if "user not found" in error_msg.lower():
                await message.answer("❌ User not found. Please check the username and try again.")
            elif "private" in error_msg.lower():
                await message.answer("🔒 This account is private. I can only analyze public accounts.")
            elif "login" in error_msg.lower() or "challenge" in error_msg.lower():
                await message.answer("🔐 Instagram is requesting verification. Please try again later.")
            else:
                await message.answer("⚠️ An error occurred. Please try again later.")
            return
        
        user_data = result['data']
        
        # Prepare response
        response = f"""
📷 <b>Instagram Profile Information</b>

👤 <b>Basic Info:</b>
• <b>Username:</b> @{user_data['username']}
• <b>Full Name:</b> {user_data['full_name']}
• <b>Verified:</b> {'✅ Yes' if user_data['is_verified'] else '❌ No'}
• <b>Private:</b> {'🔒 Yes' if user_data['is_private'] else '🌐 No'}
• <b>Business Account:</b> {'✅ Yes' if user_data['is_business'] else '❌ No'}
• <b>Category:</b> {user_data['category']}

📊 <b>Statistics:</b>
• <b>Followers:</b> {user_data['follower_count']:,}
• <b>Following:</b> {user_data['following_count']:,}
• <b>Posts:</b> {user_data['media_count']:,}

📝 <b>Bio:</b>
{user_data['biography'] or 'No bio available'}

🔗 <b>External URL:</b> {user_data['external_url'] or 'Not provided'}
"""
        
        # Add locations if available
        if user_data['frequent_locations']:
            response += f"📍 <b>Frequent Locations:</b> {', '.join(user_data['frequent_locations'])}\n"
        
        # Send profile photo if available
        if user_data['profile_pic_url']:
            try:
                await message.answer_photo(
                    user_data['profile_pic_url'],
                    caption=response
                )
            except Exception as e:
                logger.warning(f"Couldn't send photo: {e}")
                await message.answer(response)
        else:
            await message.answer(response)
        
        # Send contact information separately
        contact_text = f"""
📞 <b>Contact Information for @{user_data['username']}:</b>

{format_contact_info(user_data['contact_info'])}
"""
        await message.answer(contact_text)
        
    except asyncio.TimeoutError:
        await message.answer("⏰ Request timed out. Please try again later.")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        await message.answer("⚠️ An unexpected error occurred. Please try again later.")
    finally:
        # Remove user from active queries
        active_queries.discard(user_id)

async def main():
    """Start the bot"""
    logger.info("Starting Instagram Data Extractor Bot...")
    await dp.start_polling(bot)

if __name__ == '__main__':
    # Check if credentials are provided
    if not LOGIN or not PASSW:
        logger.error("Instagram credentials not found!")
        exit(1)
    
    # Run the bot

    asyncio.run(main())
