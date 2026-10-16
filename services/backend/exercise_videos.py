"""Reviewed form demonstrations. This catalog never grants exercise clearance."""
import datetime as dt
import re

from exercise_recommendations import CATALOG

_IDS = {item["id"]: item["name"] for item in CATALOG}
_NAMES = {name: identifier for identifier, name in _IDS.items()}
_NAMES.update({"chair stands": "chair-stand", "sit to stand": "chair-stand",
               "sit-to-stand": "chair-stand", "seated movement": "seated"})
_VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
_REVIEWED = {
    "chair-stand": {
        "video_id": "29WFLqHgYZ0", "title": "Sit to stand", "language": "en",
        "demonstrated_movement": "Rising from a chair and returning to sitting",
        "source": "NHS inform", "review_date": "2026-10-16",
        "cautions": "Use the stable chair and support your doctor specified; do not copy repetitions or pace from the video.",
    },
    "seated": {
        "video_id": "8BcPHWGQO44", "title": "Seated Exercises for Older Adults", "language": "en",
        "demonstrated_movement": "Seated toe, heel, leg, knee, hip and upper-back movements",
        "source": "Dartmouth Health Aging Resource Center", "review_date": "2026-10-16",
        "cautions": "This video shows several movements. Do only the seated movement your doctor specifically approved; ask which one if unclear.",
    },
}


def _valid_video(video):
    try:
        return (bool(_VIDEO_ID.fullmatch(video["video_id"])) and
                dt.date.fromisoformat(video["review_date"]) <= dt.date.today() and
                all(isinstance(video[key], str) and video[key].strip() for key in
                    ("title", "language", "demonstrated_movement", "source", "cautions")))
    except (KeyError, TypeError, ValueError):
        return False


def video_for_activity(activity):
    """Exact reviewed name/alias matching prevents a different movement being shown."""
    if not isinstance(activity, str):
        return None
    identifier = _NAMES.get(" ".join(activity.lower().split()))
    video = _REVIEWED.get(identifier)
    if not video or not _valid_video(video):
        return None
    return {"exercise_id": identifier, "url": f"https://www.youtube.com/watch?v={video['video_id']}", **video}


def videos_for_activities(activities):
    return {activity: video for activity in activities
            if (video := video_for_activity(activity)) is not None}
