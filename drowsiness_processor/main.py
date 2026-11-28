import numpy as np
import base64
import cv2
from datetime import datetime

from drowsiness_processor.extract_points.point_extractor import PointsExtractor
from drowsiness_processor.data_processing.main import PointsProcessing
from drowsiness_processor.drowsiness_features.processing import FeaturesDrowsinessProcessing
from drowsiness_processor.visualization.main import ReportVisualizer
from drowsiness_processor.reports.main import DrowsinessReports


class DrowsinessDetectionSystem:
    def __init__(self):
        self.points_extractor = PointsExtractor()
        self.points_processing = PointsProcessing()
        self.features_processing = FeaturesDrowsinessProcessing()
        self.visualizer = ReportVisualizer()
        self.reports = DrowsinessReports('drowsiness_processor/reports/august/drowsiness_report.csv')
        self.json_report: dict = {}
        self.last_telemetry: dict = {}

    def run_bytes(self, picture_bytes: bytes):
        # convert bytes to OpenCV image
        picture = cv2.imdecode(np.frombuffer(picture_bytes, np.uint8), cv2.IMREAD_COLOR)
        return self.frame_processing(picture)

    def run(self, picture_base64: str):
        # decode base64
        picture_bytes = base64.b64decode(picture_base64)
        return self.run_bytes(picture_bytes)

    def build_realtime_telemetry(self, face_detected: bool, features_data: dict | None) -> dict:
        timestamp = datetime.now().isoformat()
        if not face_detected or features_data is None:
            estimators = self.features_processing.features_drowsiness
            eye_rub_1 = estimators['eye_rub_first_hand']
            eye_rub_2 = estimators['eye_rub_second_hand']
            flicker_est = estimators['flicker_and_micro_sleep']
            pitch_est = estimators['pitch']
            yawn_est = estimators['yawn']
            return {
                'timestamp': timestamp,
                'rostro_detectado': False,
                'metricas': {
                    'frotar_ojo_mano_1': {
                        'conteo': eye_rub_1.eye_rub_counter_right.eye_rub_count + eye_rub_1.eye_rub_counter_left.eye_rub_count,
                        'activo': False,
                        'lado': None,
                        'duraciones': eye_rub_1.eye_rub_counter_right.get_durations() + eye_rub_1.eye_rub_counter_left.get_durations(),
                    },
                    'frotar_ojo_mano_2': {
                        'conteo': eye_rub_2.eye_rub_counter_right.eye_rub_count + eye_rub_2.eye_rub_counter_left.eye_rub_count,
                        'activo': False,
                        'lado': None,
                        'duraciones': eye_rub_2.eye_rub_counter_right.get_durations() + eye_rub_2.eye_rub_counter_left.get_durations(),
                    },
                    'parpadeo': {
                        'conteo': flicker_est.flicker_counter.flicker_count,
                        'ojos_cerrados': False,
                    },
                    'microsueno': {
                        'conteo': flicker_est.micro_sleep_counter.micro_sleep_count,
                        'alerta': flicker_est.micro_sleep_counter.micro_sleep_count >= 1,
                        'duraciones': flicker_est.micro_sleep_counter.get_durations(),
                    },
                    'cabeceo': {
                        'conteo': pitch_est.pitch_counter.pitch_count,
                        'cabeza_abajo': False,
                        'posicion': '',
                        'alerta': pitch_est.pitch_counter.pitch_count >= 1,
                        'duraciones': pitch_est.pitch_counter.get_durations(),
                    },
                    'bostezo': {
                        'conteo': yawn_est.yawn_counter.yawn_count,
                        'boca_abierta': False,
                        'duraciones': yawn_est.yawn_counter.get_durations(),
                    },
                },
                'eventos': [],
            }

        er1 = features_data.get('eye_rub_first_hand') or {}
        er2 = features_data.get('eye_rub_second_hand') or {}
        fm = features_data.get('flicker_and_micro_sleep') or {}
        pitch = features_data.get('pitch') or {}
        yawn = features_data.get('yawn') or {}

        eventos = []
        if fm.get('flicker_event'):
            eventos.append({
                'tipo': 'parpadeo',
                'mensaje': 'Parpadeo detectado',
                'duracion': 0,
                'conteo': fm.get('flicker_count', 0),
                'timestamp': timestamp,
            })
        if er1.get('eye_rub_event'):
            eventos.append({
                'tipo': 'frotar_ojo_mano_1',
                'mensaje': 'Frotar ojo (1ra mano)',
                'duracion': er1.get('eye_rub_event_duration', 0),
                'conteo': er1.get('eye_rub_count', 0),
                'timestamp': timestamp,
            })
        if er2.get('eye_rub_event'):
            eventos.append({
                'tipo': 'frotar_ojo_mano_2',
                'mensaje': 'Frotar ojo (2da mano)',
                'duracion': er2.get('eye_rub_event_duration', 0),
                'conteo': er2.get('eye_rub_count', 0),
                'timestamp': timestamp,
            })
        if yawn.get('yawn_event'):
            eventos.append({
                'tipo': 'bostezo',
                'mensaje': 'Bostezo detectado',
                'duracion': yawn.get('yawn_event_duration', 0),
                'conteo': yawn.get('yawn_count', 0),
                'timestamp': timestamp,
            })
        if fm.get('micro_sleep_event'):
            eventos.append({
                'tipo': 'microsueno',
                'mensaje': 'Alerta: Microsueño detectado',
                'duracion': fm.get('micro_sleep_event_duration', 0),
                'conteo': fm.get('micro_sleep_count', 0),
                'timestamp': timestamp,
            })
        if pitch.get('pitch_event'):
            eventos.append({
                'tipo': 'cabeceo',
                'mensaje': 'Alerta: Cabeceo detectado',
                'duracion': pitch.get('pitch_event_duration', 0),
                'conteo': pitch.get('pitch_count', 0),
                'timestamp': timestamp,
            })

        return {
            'timestamp': timestamp,
            'rostro_detectado': True,
            'metricas': {
                'frotar_ojo_mano_1': {
                    'conteo': er1.get('eye_rub_count', 0),
                    'activo': bool(er1.get('eye_rub_active', False)),
                    'lado': er1.get('eye_rub_side'),
                    'duraciones': er1.get('eye_rub_durations', []),
                },
                'frotar_ojo_mano_2': {
                    'conteo': er2.get('eye_rub_count', 0),
                    'activo': bool(er2.get('eye_rub_active', False)),
                    'lado': er2.get('eye_rub_side'),
                    'duraciones': er2.get('eye_rub_durations', []),
                },
                'parpadeo': {
                    'conteo': fm.get('flicker_count', 0),
                    'ojos_cerrados': bool(fm.get('eyes_closed', False)),
                },
                'microsueno': {
                    'conteo': fm.get('micro_sleep_count', 0),
                    'alerta': fm.get('micro_sleep_count', 0) >= 1,
                    'duraciones': fm.get('micro_sleep_durations', []),
                },
                'cabeceo': {
                    'conteo': pitch.get('pitch_count', 0),
                    'cabeza_abajo': bool(pitch.get('head_down', False)),
                    'posicion': pitch.get('head_position', ''),
                    'alerta': pitch.get('pitch_count', 0) >= 1,
                    'duraciones': pitch.get('pitch_durations', []),
                },
                'bostezo': {
                    'conteo': yawn.get('yawn_count', 0),
                    'boca_abierta': bool(yawn.get('mouth_open', False)),
                    'duraciones': yawn.get('yawn_durations', []),
                },
            },
            'eventos': eventos,
        }

    def frame_processing(self, face_image: np.ndarray):
        key_points, control_process, sketch = self.points_extractor.process(face_image)
        if control_process:
            points_processed = self.points_processing.main(key_points)
            drowsiness_features_processed = self.features_processing.main(points_processed)
            sketch = self.visualizer.visualize_all_reports(sketch, drowsiness_features_processed)
            self.reports.main(drowsiness_features_processed)
            self.json_report = self.reports.generate_json_report(drowsiness_features_processed)
            self.last_telemetry = self.build_realtime_telemetry(True, drowsiness_features_processed)
        else:
            self.last_telemetry = self.build_realtime_telemetry(False, None)
        return face_image, sketch, self.json_report
