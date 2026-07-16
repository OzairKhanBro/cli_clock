from plyer import notification as _plyer_notification


def send_notification(title: str, message: str) -> None:
    try:
        _plyer_notification.notify(title=title, message=message, timeout=10)
    except Exception:
        print(f"[notification] {title}: {message}")
