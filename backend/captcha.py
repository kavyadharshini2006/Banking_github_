

import random
import uuid
from datetime import datetime, timedelta

# Temporary CAPTCHA storage
captcha_store = {}

# ==========================================
# GENERATE CAPTCHA
# ==========================================

def generate_captcha():

    captcha_id = str(uuid.uuid4())

    num1 = random.randint(1, 9)
    num2 = random.randint(1, 9)

    question = f"What is {num1} + {num2}?"
    answer = str(num1 + num2)

    captcha_store[captcha_id] = {
        "answer": answer,
        "expires": datetime.utcnow() + timedelta(minutes=5)
    }

    return {
        "captcha_id": captcha_id,
        "question": question
    }

# ==========================================
# VERIFY CAPTCHA
# ==========================================

def verify_captcha(captcha_id: str, captcha_answer: str):

    captcha = captcha_store.get(captcha_id)

    if not captcha:
        return False

    if datetime.utcnow() > captcha["expires"]:
        captcha_store.pop(captcha_id, None)
        return False

    if captcha["answer"] != str(captcha_answer).strip():
        return False

    captcha_store.pop(captcha_id, None)

    return True