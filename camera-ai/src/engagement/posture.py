"""Chi so hinh hoc tu khung xuong (PersonPose) cho tu the: cui dau, quay dau, than nghieng.

Ty le chia cho do rong vai de khong phu thuoc khoang cach toi camera. Keypoint duoi MIN_KEYPOINT_CONFIDENCE coi nhu
khong thay; thieu keypoint thi tra None thay vi doan. Hong hay bi ban che nen chi so than (torso) thuong la None.
"""

import math
from typing import Optional, Tuple

from src.detection.pose_detector import PersonPose

MIN_KEYPOINT_CONFIDENCE = 0.3
MIN_SHOULDER_WIDTH_PIXELS = 5.0  # vai hep hon: nguoi qua xa hoac phat hien loi, ty le vo nghia
DEFAULT_HEAD_TURN_RATIO = 0.12  # mui lech ngang >= 12% do rong vai so voi trung diem vai: dau quay sang ben

Keypoint = Tuple[float, float, float]


def confident(*keypoints: Optional[Keypoint]) -> bool:
    return all(kp is not None and kp[2] >= MIN_KEYPOINT_CONFIDENCE for kp in keypoints)


def _midpoint(a: Keypoint, b: Keypoint) -> Tuple[float, float]:
    return ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)


def shoulder_center(person: PersonPose) -> Optional[Tuple[float, float]]:
    """Trung diem 2 vai; None neu thieu 1 vai."""
    left, right = person.get_keypoint("left_shoulder"), person.get_keypoint("right_shoulder")
    return _midpoint(left, right) if confident(left, right) else None


def shoulder_width(person: PersonPose) -> Optional[float]:
    """Do rong vai (pixel), thuoc do chuan hoa; None neu thieu vai hoac vai qua hep."""
    left, right = person.get_keypoint("left_shoulder"), person.get_keypoint("right_shoulder")
    if not confident(left, right):
        return None
    width = math.hypot(left[0] - right[0], left[1] - right[1])
    return width if width >= MIN_SHOULDER_WIDTH_PIXELS else None


def compute_head_drop_ratio(person: PersonPose) -> Optional[float]:
    """(do cao mui - do cao duong vai) / do rong vai: lon khi ngoi thang (~0.6), gan 0 hoac am khi cui sat ban.
    Chi co nghia voi camera frontal hoac nghieng nhe."""
    nose, width = person.get_keypoint("nose"), shoulder_width(person)
    if width is None or not confident(nose):
        return None
    return (shoulder_center(person)[1] - nose[1]) / width


def compute_head_turn_ratio(person: PersonPose) -> Optional[float]:
    """Do lech ngang cua mui so voi trung diem vai / do rong vai: am = sang trai anh, duong = sang phai.

    Ghe o ria khung hinh lech khac 0 ca khi nhin thang (-0.3 den -0.5 tren clip that), nen so voi tu the nhin thang
    cua chinh ghe do (posture_monitor.FrontalBaseline), khong so voi 0."""
    nose, width = person.get_keypoint("nose"), shoulder_width(person)
    if width is None or not confident(nose):
        return None
    return (nose[0] - shoulder_center(person)[0]) / width


def compute_eye_distance_ratio(person: PersonPose) -> Optional[float]:
    """Khoang cach 2 mat / do rong vai: lon nhat khi mat huong thang camera, nho lai khi quay hoac cui dau.
    Dung de chon cac khung "nhin thang" cua 1 ghe (posture_monitor.FrontalBaseline)."""
    left_eye, right_eye = person.get_keypoint("left_eye"), person.get_keypoint("right_eye")
    width = shoulder_width(person)
    if width is None or not confident(left_eye, right_eye):
        return None
    return math.hypot(left_eye[0] - right_eye[0], left_eye[1] - right_eye[1]) / width


def compute_ear_eye_offset(person: PersonPose) -> Optional[float]:
    """(do cao tai - do cao mat) / do rong vai (truc y anh huong xuong): cui xuong ban thi mat ha thap con tai gan
    nhu yen, gia tri giam. Tach "cui xuong ban" voi "quay dau" tot nhat (AUC 0.86, docs/calibration.md).
    Can 2 mat va it nhat 1 tai."""
    left_eye, right_eye = person.get_keypoint("left_eye"), person.get_keypoint("right_eye")
    ears = [kp for kp in (person.get_keypoint("left_ear"), person.get_keypoint("right_ear")) if confident(kp)]
    width = shoulder_width(person)
    if width is None or not ears or not confident(left_eye, right_eye):
        return None
    return (sum(kp[1] for kp in ears) / len(ears) - (left_eye[1] + right_eye[1]) / 2.0) / width


def compute_face_visibility_score(person: PersonPose) -> Optional[float]:
    """Confidence trung binh cua mui va 2 mat (0-1): thap khi mat khong huong ve camera (quay lung, hoac cui dau
    voi camera tu tren xuong). None neu khong co keypoint mat nao."""
    face = [person.get_keypoint(name) for name in ("nose", "left_eye", "right_eye")]
    confidences = [kp[2] for kp in face if kp is not None]
    return sum(confidences) / len(confidences) if confidences else None


def compute_torso_vector_angle(person: PersonPose) -> Optional[float]:
    """Goc (do) cua vector trung diem vai -> trung diem hong so voi truc doc cua anh: 0 la than thang dung, tri
    tuyet doi cang lon cang nghieng. Can ca 2 hong."""
    left_shoulder, right_shoulder = person.get_keypoint("left_shoulder"), person.get_keypoint("right_shoulder")
    left_hip, right_hip = person.get_keypoint("left_hip"), person.get_keypoint("right_hip")
    if not confident(left_shoulder, right_shoulder, left_hip, right_hip):
        return None
    shoulders, hips = _midpoint(left_shoulder, right_shoulder), _midpoint(left_hip, right_hip)
    return math.degrees(math.atan2(hips[0] - shoulders[0], hips[1] - shoulders[1]))
