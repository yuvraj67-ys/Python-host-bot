import os
import sys
import zipfile
import subprocess
import shutil
import asyncio
import signal
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, filters

# Aapka Token
BOT_TOKEN = "8140279323:AAGnHopxdBpaiuxC0bl9S8IGD16V0TrG8hE"

# Running processes ko track karne ke liye
running_processes = {}

async def stop_previous_process(user_id, update):
    """Purane chal rahe bot ko band karta hai"""
    if user_id in running_processes:
        try:
            process = running_processes[user_id]
            process.terminate()  # Soft kill
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()   # Hard kill
            
            del running_processes[user_id]
            await update.message.reply_text("🔄 Purana bot band kar diya gaya.")
        except Exception as e:
            print(f"Error killing process: {e}")

async def install_requirements(working_dir, update):
    """requirements.txt milne par libraries install karta hai"""
    req_file = os.path.join(working_dir, "requirements.txt")
    if os.path.exists(req_file):
        await update.message.reply_text("📦 'requirements.txt' mili. Libraries install kar raha hoon...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], cwd=working_dir)
            await update.message.reply_text("✅ Installation Complete.")
        except subprocess.CalledProcessError:
            await update.message.reply_text("⚠️ Warning: Kuch libraries install nahi ho payin.")

async def handle_zip_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    chat_id = update.effective_chat.id
    
    # 1. Purana process roko
    await stop_previous_process(user_id, update)

    file = await update.message.document.get_file()
    
    # 2. Setup Directories
    base_folder = os.getcwd()
    user_folder = os.path.join(base_folder, "downloads", str(user_id))
    
    # Clean fresh start
    if os.path.exists(user_folder):
        shutil.rmtree(user_folder)
    os.makedirs(user_folder, exist_ok=True)
    
    zip_path = os.path.join(user_folder, "bot_file.zip")
    extract_dir = os.path.join(user_folder, "extracted")
    
    await update.message.reply_text("📥 Zip download ho rahi hai...")

    # 3. Extract Zip
    try:
        await file.download_to_drive(zip_path)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(extract_dir)
    except Exception as e:
        await update.message.reply_text(f"❌ Zip kharab hai: {e}")
        return

    # 4. Find main.py (Smart Search)
    script_path = None
    working_dir = None

    for root, dirs, files in os.walk(extract_dir):
        if "main.py" in files:
            script_path = os.path.join(root, "main.py")
            working_dir = root
            break
    
    if not script_path:
        await update.message.reply_text("❌ Error: Zip ke andar 'main.py' nahi mili!")
        return

    # 5. Install Dependencies (Agar requirements.txt ho)
    await install_requirements(working_dir, update.message)

    await update.message.reply_text(f"🚀 Bot Start kar raha hoon...\nLogs niche aayenge 👇")

    # 6. Run the Script
    try:
        # '-u' flag python ko unbuffered banata hai taaki logs turant aayein
        process = subprocess.Popen(
            [sys.executable, "-u", script_path], 
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, # Error aur Output merge kar diya
            text=True,
            cwd=working_dir,
            bufsize=1 
        )
        
        running_processes[user_id] = process

        # 7. Real-time Log Reader
        while True:
            # Check if process died
            if process.poll() is not None:
                break
            
            output = process.stdout.readline()
            if output:
                line = output.strip()
                if line:
                    print(f"Log: {line}") # Console me bhi dikhega
                    try:
                        # Sirf important logs bhejein taaki Telegram block na kare
                        # Agar sab bhejna hai to 'if' hata dein
                        await context.bot.send_message(chat_id=chat_id, text=f"🔹 {line}")
                    except Exception:
                        await asyncio.sleep(2) # Flood wait protection

            await asyncio.sleep(0.01)

        # 8. Agar process crash ho gaya
        return_code = process.poll()
        if return_code != 0:
             await update.message.reply_text(f"⚠️ Script Crash ho gayi! (Code: {return_code})")
        else:
             await update.message.reply_text("🛑 Script successfully band hui.")

    except Exception as e:
        await update.message.reply_text(f"❌ Critical Error: {e}")
    finally:
        if user_id in running_processes:
            del running_processes[user_id]

async def stop_bot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Command se bot rokne ke liye"""
    user_id = update.effective_user.id
    if user_id in running_processes:
        await stop_previous_process(user_id, update.message)
    else:
        await update.message.reply_text("❓ Koi active bot nahi chal raha.")

if __name__ == '__main__':
    application = ApplicationBuilder().token(BOT_TOKEN).build()
    
    # Handlers
    application.add_handler(MessageHandler(filters.Document.MimeType("application/zip"), handle_zip_upload))
    application.add_handler(MessageHandler(filters.COMMAND & filters.Regex("stop"), stop_bot))
    
    print("🤖 ULTRA HOST BOT is Running...")
    application.run_polling()