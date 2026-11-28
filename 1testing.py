import cv2

# Try camera index 0, 1, 2, etc.
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)

while True:
    ret, frame = cap.read()

    if not ret:
        print("Cannot access camera")
        break

    cv2.imshow("GoPro HERO10 Live Feed", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()