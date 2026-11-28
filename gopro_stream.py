import cv2
from flask import Flask, Response

app = Flask(__name__)

# Menggunakan indeks kamera 0 (sama seperti kod ujian awak yang berjaya sebelum ni)
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)

def generate_frames():
    while True:
        success, frame = cap.read()
        if not success:
            print("Cannot access camera")
            break
        else:
            # Kecilkan saiz frame supaya paparan di dashboard lancar & tiada lag
            frame = cv2.resize(frame, (640, 360))
            
            # Tukar frame kepada format imej JPEG
            ret, buffer = cv2.imencode('.jpg', frame)
            frame_bytes = buffer.tobytes()
            
            # Hantar bingkai video secara berterusan (MJPEG)
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == '__main__':
    # Jalankan pelayan web tempatan pada port 5050 (elak bertembung dengan OctoPrint)
    app.run(host='0.0.0.0', port=5050, threaded=True)