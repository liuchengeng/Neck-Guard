from __future__ import annotations

import cv2

from camera.capture import CameraCapture
from vision.pose_detector import PoseDetector


def main() -> None:
    camera = CameraCapture(camera_index=0)
    pose_detector = PoseDetector()

    if not camera.open():
        print("Error: Could not open webcam.")
        pose_detector.close()
        return

    print("NeckGuard is running. Press 'q' to quit.")

    try:
        while True:
            success, frame = camera.read()
            if not success or frame is None:
                print("Warning: Failed to read frame from webcam. Exiting.")
                break

            results = pose_detector.process(frame)
            output_frame = pose_detector.draw(frame, results)

            cv2.imshow("NeckGuard", output_frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        camera.release()
        pose_detector.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

