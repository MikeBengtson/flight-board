"""Distances (nautical miles) and bearings on a sphere."""
from math import asin, atan2, cos, degrees, radians, sin, sqrt

NM_PER_MI = 0.868976


def distance_nm(lat1, lon1, lat2, lon2):
    p1, p2 = radians(lat1), radians(lat2)
    h = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin(radians(lon2 - lon1) / 2) ** 2
    return 2 * 3440.065 * asin(min(1, sqrt(h)))


def bearing(lat1, lon1, lat2, lon2):
    p1, p2, dl = radians(lat1), radians(lat2), radians(lon2 - lon1)
    return degrees(atan2(sin(dl) * cos(p2), cos(p1) * sin(p2) - sin(p1) * cos(p2) * cos(dl))) % 360


def angle_between(a, b):
    return abs((a - b + 180) % 360 - 180)
