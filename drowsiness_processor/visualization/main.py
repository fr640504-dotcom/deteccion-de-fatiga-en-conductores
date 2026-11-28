import numpy as np
import cv2
import time
from typing import Tuple


class ReportVisualizer:
    def __init__(self):
        self.coordinates = {
            'eye_rub_first_hand': (10, 20),
            'eye_rub_second_hand': (10, 100),
            'flicker': (10, 180),
            'micro_sleep': (10, 260),
            'pitch': (10, 340),
            'yawn': (10, 420),
        }
        self.visualize_reports = {
            'eye_rub_first_hand': {'report': False, 'count': 0, 'durations': []},
            'eye_rub_second_hand': {'report': False, 'count': 0, 'durations': []},
            'flicker': {'report': False, 'count': 0},
            'micro_sleep': {'report': False, 'count': 0, 'durations': []},
            'pitch': {'report': False, 'count': 0, 'durations': []},
            'yawn': {'report': False, 'count': 0, 'durations': []}
        }
        self.times = {
            'eye_rub_first_hand': time.time(),
            'eye_rub_second_hand': time.time(),
            'flicker': time.time(),
            'yawn': time.time()
        }
        self.warnings = {
            'eye_rub_first_hand': 10,
            'eye_rub_second_hand': 10,
            'micro_sleep': 1,
            'pitch': 1,
            'flicker': 20,
            'yawn': 10
        }
        self.feature_labels = {
            'eye_rub_first_hand': 'frotar ojo (1ra mano)',
            'eye_rub_second_hand': 'frotar ojo (2da mano)',
            'flicker': 'parpadeo',
            'micro_sleep': 'microsueno',
            'pitch': 'cabeceo',
            'yawn': 'bostezo',
        }

        self.initial_position: int = 20
        self.spacing: int = 80
        self.margin: int = 40

    def draw_rectangle(self, sketch: np.ndarray, top_left: Tuple[int, int], bottom_right: Tuple[int, int],
                       color: Tuple[int, int, int]):
        cv2.rectangle(sketch, top_left, bottom_right, color, 2)

    def get_color(self, report_status: str) -> Tuple[int, int, int]:
        if report_status == 'waiting':
            return 180, 180, 180
        elif report_status == 'warning':
            return 0, 255, 255
        elif report_status == 'alarm':
            return 0, 0, 255
        elif report_status == 'normal':
            return 0, 255, 0

    def draw_report_text(self, sketch: np.ndarray, text: str, position: Tuple[int, int], color: Tuple[int, int, int]):
        cv2.putText(sketch, text, position, cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 1)

    def draw_realtime_line(self, sketch: np.ndarray, feature: str, count: int, status_tag: str,
                           position: Tuple[int, int], color: Tuple[int, int, int]):
        label = self.feature_labels.get(feature, feature.replace('_', ' '))
        text = f"{label}: {count}{status_tag}"
        self.draw_report_text(sketch, text, position, color)

    def visualize_all_reports(self, sketch: np.ndarray, report_data: dict):
        er1 = report_data.get('eye_rub_first_hand') or {}
        er2 = report_data.get('eye_rub_second_hand') or {}
        fm = report_data.get('flicker_and_micro_sleep') or {}
        pitch = report_data.get('pitch') or {}
        yawn = report_data.get('yawn') or {}

        er1_count = er1.get('eye_rub_count', 0)
        er1_active = bool(er1.get('eye_rub_active', False))
        er1_color = self.get_color('warning' if (er1_active or er1_count > self.warnings['eye_rub_first_hand']) else 'normal')
        self.draw_realtime_line(sketch, 'eye_rub_first_hand', er1_count, ' [ACTIVO]' if er1_active else '', (10, 30), er1_color)

        er2_count = er2.get('eye_rub_count', 0)
        er2_active = bool(er2.get('eye_rub_active', False))
        er2_color = self.get_color('warning' if (er2_active or er2_count > self.warnings['eye_rub_second_hand']) else 'normal')
        self.draw_realtime_line(sketch, 'eye_rub_second_hand', er2_count, ' [ACTIVO]' if er2_active else '', (10, 80), er2_color)

        flicker_count = fm.get('flicker_count', 0)
        eyes_closed = bool(fm.get('eyes_closed', False))
        flicker_color = self.get_color('warning' if (eyes_closed or flicker_count > self.warnings['flicker']) else 'normal')
        self.draw_realtime_line(sketch, 'flicker', flicker_count, ' [OJOS CERRADOS]' if eyes_closed else '', (10, 130), flicker_color)

        ms_count = fm.get('micro_sleep_count', 0)
        ms_alarm = ms_count >= self.warnings['micro_sleep']
        ms_color = self.get_color('alarm' if ms_alarm else 'normal')
        self.draw_realtime_line(sketch, 'micro_sleep', ms_count, ' [ALERTA]' if ms_alarm else '', (10, 180), ms_color)

        pitch_count = pitch.get('pitch_count', 0)
        head_down = bool(pitch.get('head_down', False))
        pitch_alarm = pitch_count >= self.warnings['pitch']
        pitch_tag = ' [CABEZA ABAJO]' if head_down else (' [ALERTA]' if pitch_alarm else '')
        pitch_color = self.get_color('alarm' if pitch_alarm else ('warning' if head_down else 'normal'))
        self.draw_realtime_line(sketch, 'pitch', pitch_count, pitch_tag, (10, 230), pitch_color)

        yawn_count = yawn.get('yawn_count', 0)
        mouth_open = bool(yawn.get('mouth_open', False))
        yawn_color = self.get_color('warning' if (mouth_open or yawn_count > self.warnings['yawn']) else 'normal')
        self.draw_realtime_line(sketch, 'yawn', yawn_count, ' [BOCA ABIERTA]' if mouth_open else '', (10, 280), yawn_color)

        return sketch
