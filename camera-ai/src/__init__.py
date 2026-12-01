"""Camera AI: cham muc do tap trung trong lop tu khung xuong, theo ghe."""

try:  # bien moi truong tu .env (CAMERA_HW_DECODE, LOG_LEVEL); python-dotenv la tuy chon
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass
