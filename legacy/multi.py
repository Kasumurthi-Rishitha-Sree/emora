import cv2



#import mediapipe as mp

import numpy as np

from scipy.spatial import distance as dist

import torch

from transformers import ViTImageProcessor, ViTForImageClassification, pipeline

import time

from datetime import datetime

from PIL import Image

import os

"""import tensorflow as tf

# TF settings

os.environ['TF_CPP_MIN_LOG_LEVEL'] = '3'

os.environ['TF_FORCE_GPU_ALLOW_GROWTH'] = 'true'

os.environ['TF_ENABLE_ONEDNN_OPTS'] = '0'

if tf.config.list_physical_devices('GPU'):

    tf.config.experimental.set_memory_growth(tf.config.list_physical_devices('GPU')[0], True)

"""
class DriverMonitor:

    def __init__(self):

        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

        print("Using device:", self.device)

        # MediaPipe

        self.mp_face_mesh = mp.solutions.face_mesh

        self.mp_hands = mp.solutions.hands

        self.mp_drawing = mp.solutions.drawing_utils

        self.mp_drawing_styles = mp.solutions.drawing_styles

        self.face_mesh = self.mp_face_mesh.FaceMesh(
    static_image_mode=False,
    max_num_faces=1,
    refine_landmarks=True,   # if it still crashes, temporarily set this to False
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

        self.hands = self.mp_hands.Hands(max_num_hands=2)

        # Counters

        self.eye_counter = 0

        self.yawn_counter = 0

        self.blink_counter = 0

        self.total_blinks = 0

        self.total_yawns = 0

        self.is_yawning = False

        self.is_drowsy = False

        self.hand_near_face = False

        self.metrics = []

        self.expression_labels = ["anger", "disgust", "fear", "happy", "neutral", "sad", "surprise"]

        # Thresholds

        self.EYE_AR_THRESH = 0.17

        self.EYE_AR_CONSEC_FRAMES = 60

        self.YAWN_THRESH = 0.53

        self.YAWN_CONSEC_FRAMES = 30

        self.HAND_FACE_DIST_THRESH = 0.13

        # Models

        print("Loading emotion model...")

        self.vit_processor = ViTImageProcessor.from_pretrained("trpakov/vit-face-expression")

        self.vit_model = ViTForImageClassification.from_pretrained("trpakov/vit-face-expression").to(self.device)

    def process_frame(self, frame):

        self.metrics = []

        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        face_res = self.face_mesh.process(rgb_frame)

        hand_res = self.hands.process(rgb_frame)

        if face_res.multi_face_landmarks:

            for face_landmarks in face_res.multi_face_landmarks:

                face_points = np.array([[p.x * frame.shape[1], p.y * frame.shape[0]] for p in face_landmarks.landmark])

                x_min, y_min = np.min(face_points, axis=0).astype(int)

                x_max, y_max = np.max(face_points, axis=0).astype(int)

                face = frame[y_min:y_max, x_min:x_max]

                if face.size == 0:

                    continue

                # Emotion detection

                face_rgb = cv2.cvtColor(face, cv2.COLOR_BGR2RGB)

                pil_image = Image.fromarray(face_rgb)

                inputs = self.vit_processor(pil_image, return_tensors="pt").to(self.device)

                with torch.no_grad():

                    outputs = self.vit_model(**inputs)

                probs = torch.nn.functional.softmax(outputs.logits, dim=-1)[0].cpu().numpy()

                # Map only selected emotions

                emotion_map = {

                    "angry": probs[self.expression_labels.index("anger")],

                    "happy": probs[self.expression_labels.index("happy")],

                    "sad": probs[self.expression_labels.index("sad")],

                    "neutral": probs[self.expression_labels.index("neutral")]

                }

                # Convert to percentages

                total = sum(emotion_map.values())

                emotion_percentages = {k: round(v / total * 100, 2) for k, v in emotion_map.items()}

                # Sort

                sorted_emotions = sorted(emotion_percentages.items(), key=lambda x: x[1], reverse=True)

                # Display top emotion on frame

                top_emotion, top_value = sorted_emotions[0]

                cv2.putText(frame, f"{top_emotion.upper()} ({top_value}%)",

                            (x_min, y_min - 10),

                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)

                # Add percentages to side panel

                for emo, val in sorted_emotions:

                    self.metrics.append((emo.upper(), f"{val}%"))

                # Draw face mesh

                self.mp_drawing.draw_landmarks(

                    frame, face_landmarks, self.mp_face_mesh.FACEMESH_CONTOURS,

                    landmark_drawing_spec=self.mp_drawing.DrawingSpec(color=(0,255,0), thickness=1),

                    connection_drawing_spec=self.mp_drawing.DrawingSpec(color=(255,255,255), thickness=1)

                )

                # EAR & MAR

                left_eye = np.array([[face_landmarks.landmark[p].x * frame.shape[1], face_landmarks.landmark[p].y * frame.shape[0]]

                                     for p in [33, 160, 158, 133, 153, 144]])

                right_eye = np.array([[face_landmarks.landmark[p].x * frame.shape[1], face_landmarks.landmark[p].y * frame.shape[0]]

                                      for p in [362, 385, 387, 263, 373, 380]])

                mouth = np.array([[face_landmarks.landmark[p].x * frame.shape[1], face_landmarks.landmark[p].y * frame.shape[0]]

                                  for p in [61, 62, 63, 64, 65, 66, 67]])

                ear = self.calculate_ear(left_eye, right_eye)

                mar = self.calculate_mar(mouth)

                self.metrics.extend([

                    ("EAR", f"{ear:.2f}"),

                    ("MAR", f"{mar:.2f}")

                ])

                # Drowsy + Yawn

                if ear < self.EYE_AR_THRESH:

                    self.eye_counter += 1

                    if self.eye_counter >= self.EYE_AR_CONSEC_FRAMES:

                        self.is_drowsy = True

                        cv2.putText(frame, "DROWSY!", (50,50), cv2.FONT_HERSHEY_SIMPLEX, 1, (0,0,255), 2)

                else:

                    self.eye_counter = 0

                    self.is_drowsy = False

                if mar < self.YAWN_THRESH:

                    self.yawn_counter += 1

                    if self.yawn_counter >= self.YAWN_CONSEC_FRAMES:

                        self.is_yawning = True

                        cv2.putText(frame, "YAWNING!", (50,90), cv2.FONT_HERSHEY_SIMPLEX, 1, (0,0,255), 2)

                else:

                    self.yawn_counter = 0

                    self.is_yawning = False

        # Draw panel

        self.draw_panel(frame)

        return frame

    def calculate_ear(self, left_eye, right_eye):

        A = dist.euclidean(left_eye[1], left_eye[5])

        B = dist.euclidean(left_eye[2], left_eye[4])

        C = dist.euclidean(left_eye[0], left_eye[3])

        return (A + B) / (2*C)

    def calculate_mar(self, mouth):

        A = dist.euclidean(mouth[2], mouth[6])

        B = dist.euclidean(mouth[3], mouth[5])

        C = dist.euclidean(mouth[0], mouth[4])

        return (A + B) / (2*C)

    def draw_panel(self, frame):

        h = len(self.metrics) * 25 + 20

        cv2.rectangle(frame, (10,10), (280, h), (0,0,0), -1)

        for i,(label,val) in enumerate(self.metrics):

            cv2.putText(frame, f"{label}: {val}", (20, 35 + i*25),

                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,255,255), 2)

    def start_monitoring(self):

        cap = cv2.VideoCapture(0)

        while cap.isOpened():

            ret, frame = cap.read()

            if not ret: break

            out = self.process_frame(frame)

            cv2.imshow("Emotion Detection", out)

            if cv2.waitKey(1) & 0xFF == ord('q'):

                break

        cap.release()

        cv2.destroyAllWindows()

if __name__ == "__main__":

    monitor = DriverMonitor()

    monitor.start_monitoring()

