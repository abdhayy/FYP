"""Show each camera OpenCV can open, so you can find the GoPro's index. Press any key for the next one."""
import cv2

for i in range(6):
    cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
    ok, frame = cap.read()
    if ok:
        print(f"Camera {i}: OK {frame.shape[1]}x{frame.shape[0]}  (press any key for next)")
        cv2.imshow(f"Camera index {i}", frame)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    else:
        print(f"Camera {i}: none")
    cap.release()
