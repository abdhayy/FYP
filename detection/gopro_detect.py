"""
GoPro live stream + YOLO spaghetti-failure detection for the Ender-3.

Replaces gopro_stream.py. Same video URL, so the Node-RED dashboard keeps working:
    http://<this PC>:5050/video_feed   live video with detection boxes
    http://<this PC>:5050/status       latest detection result (JSON)
    http://<this PC>:5050/snapshot     one JPEG frame

and publishes the result to MQTT (default topic ainaa/ender3/failure) for Node-RED.

Usage (Windows PowerShell, in this folder, with best.pt from the Colab notebook):
    python gopro_detect.py                         # camera 0, model best.pt
    python gopro_detect.py --source 1              # GoPro is camera index 1
    python gopro_detect.py --source test.mp4       # run on a recorded video (for testing / report)
    python gopro_detect.py --pause-print           # also pause OctoPrint when a failure is confirmed
"""
import argparse, json, os, threading, time, urllib.request
from collections import deque
from datetime import datetime

import cv2
from flask import Flask, Response, jsonify

# ----------------------------------------------------------------------------- settings
p = argparse.ArgumentParser(description="GoPro stream + spaghetti detection")
p.add_argument("--source", default="0", help="camera index (0, 1, 2...), video file, or stream URL")
p.add_argument("--model", default="best.pt", help="YOLO weights trained on the spaghetti dataset")
p.add_argument("--conf", type=float, default=0.5, help="minimum confidence for a detection")
p.add_argument("--imgsz", type=int, default=640, help="inference size (use the size you trained with)")
p.add_argument("--classes", default="", help="comma-separated class names that count as failure (default: all)")
p.add_argument("--window", type=int, default=10, help="number of recent checks to look at")
p.add_argument("--votes", type=int, default=7, help="how many of those must detect spaghetti to raise FAILURE")
p.add_argument("--interval", type=float, default=0.5, help="seconds between detection checks")
p.add_argument("--port", type=int, default=5050)
p.add_argument("--mqtt-host", default="broker.hivemq.com")
p.add_argument("--mqtt-port", type=int, default=1883)
p.add_argument("--topic", default="ainaa/ender3/failure")
p.add_argument("--pause-print", action="store_true", help="pause the OctoPrint job when FAILURE is confirmed")
p.add_argument("--octoprint-url", default="http://127.0.0.1:5000")
p.add_argument("--octoprint-key", default=os.environ.get("OCTOPRINT_API_KEY", ""),
               help="OctoPrint API key (or set the OCTOPRINT_API_KEY environment variable)")
p.add_argument("--save-dir", default="failures", help="folder for snapshots of confirmed failures")
args = p.parse_args()

# ----------------------------------------------------------------------------- shared state
lock = threading.Lock()
latest_frame = None            # newest raw camera frame
detections = []                # [(x1, y1, x2, y2, name, conf)] from the newest check
history = deque(maxlen=args.window)
state = {"status": "STARTING", "failure": False, "confidence": 0.0, "detections": 0,
         "votes": 0, "window": args.window, "infer_ms": 0, "camera": False, "ts": ""}


# ----------------------------------------------------------------------------- camera thread
def open_camera():
    src = args.source
    if src.isdigit():
        idx = int(src)
        return cv2.VideoCapture(idx, cv2.CAP_DSHOW) if os.name == "nt" else cv2.VideoCapture(idx)
    return cv2.VideoCapture(src)


def camera_loop():
    """Read frames non-stop so every viewer and the detector share one camera."""
    global latest_frame
    is_file = os.path.isfile(args.source)
    cap = open_camera()
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    while True:
        ok, frame = cap.read()
        if not ok:
            if is_file:                                   # loop recorded videos
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            with lock:
                state["camera"] = False
            print("Cannot read camera - retrying in 2 s (is the GoPro Webcam preview on?)")
            cap.release(); time.sleep(2); cap = open_camera()
            continue
        with lock:
            latest_frame = frame
            state["camera"] = True
        if is_file:
            time.sleep(1 / fps)                           # play files at real speed


# ----------------------------------------------------------------------------- MQTT
mqtt_client = None
try:
    import paho.mqtt.client as mqtt
    try:
        mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    except AttributeError:                                # paho-mqtt 1.x
        mqtt_client = mqtt.Client()
    mqtt_client.connect_async(args.mqtt_host, args.mqtt_port, keepalive=30)
    mqtt_client.loop_start()
except Exception as e:                                    # detection still works without MQTT
    print("MQTT disabled:", e)
    mqtt_client = None


def publish(retain=False):
    if mqtt_client is not None:
        with lock:
            payload = json.dumps(state)
        mqtt_client.publish(args.topic, payload, qos=0, retain=retain)


# ----------------------------------------------------------------------------- OctoPrint
def pause_octoprint():
    if not args.octoprint_key:
        print("--pause-print set but no OctoPrint API key given - not pausing")
        return
    req = urllib.request.Request(args.octoprint_url.rstrip("/") + "/api/job", method="POST",
                                 data=json.dumps({"command": "pause", "action": "pause"}).encode(),
                                 headers={"Content-Type": "application/json", "X-Api-Key": args.octoprint_key})
    try:
        urllib.request.urlopen(req, timeout=5)
        print("OctoPrint: print paused")
    except Exception as e:
        print("OctoPrint pause failed:", e)


# ----------------------------------------------------------------------------- detector thread
def draw(frame, dets, st):
    out = frame.copy()
    for x1, y1, x2, y2, name, conf in dets:
        cv2.rectangle(out, (x1, y1), (x2, y2), (0, 0, 255), 3)
        label = f"{name} {conf:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        cv2.rectangle(out, (x1, max(0, y1 - th - 10)), (x1 + tw + 8, y1), (0, 0, 255), -1)
        cv2.putText(out, label, (x1 + 4, y1 - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    banner = f"{st['status']}  votes {st['votes']}/{st['window']}"
    colour = (0, 0, 220) if st["failure"] else (40, 160, 40)
    cv2.rectangle(out, (0, 0), (out.shape[1], 40), colour, -1)
    cv2.putText(out, banner, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
    return out


def detector_loop():
    from ultralytics import YOLO                          # imported here so the stream starts fast
    model = YOLO(args.model)
    names = model.names
    wanted = {c.strip().lower() for c in args.classes.split(",") if c.strip()}
    target_ids = {i for i, n in names.items() if not wanted or n.lower() in wanted}
    print("Model classes:", names)
    print("Counted as failure:", [names[i] for i in sorted(target_ids)])
    last_heartbeat, was_failure = 0, False

    while True:
        t0 = time.time()
        with lock:
            frame = None if latest_frame is None else latest_frame.copy()
        if frame is None:
            time.sleep(0.2); continue

        r = model.predict(frame, conf=args.conf, imgsz=args.imgsz, verbose=False)[0]
        dets = []
        for b in r.boxes:
            cls = int(b.cls)
            if cls in target_ids:
                x1, y1, x2, y2 = map(int, b.xyxy[0].tolist())
                dets.append((x1, y1, x2, y2, names[cls], float(b.conf)))
        history.append(bool(dets))
        votes = sum(history)
        failure = votes >= args.votes

        with lock:
            detections[:] = dets
            state.update(status="FAILURE" if failure else ("WARNING" if votes else "OK"),
                         failure=failure, votes=votes, detections=len(dets),
                         confidence=round(max((d[5] for d in dets), default=0.0), 3),
                         infer_ms=int((time.time() - t0) * 1000),
                         ts=datetime.now().isoformat(timespec="seconds"))
            st = dict(state)

        if failure and not was_failure:                   # failure just confirmed
            print(f"[{st['ts']}] SPAGHETTI FAILURE confirmed ({votes}/{args.window}, conf {st['confidence']})")
            os.makedirs(args.save_dir, exist_ok=True)
            cv2.imwrite(os.path.join(args.save_dir, datetime.now().strftime("failure_%Y%m%d_%H%M%S.jpg")),
                        draw(frame, dets, st))
            if args.pause_print:
                threading.Thread(target=pause_octoprint, daemon=True).start()
        if failure != was_failure or time.time() - last_heartbeat > 2:
            publish(retain=True); last_heartbeat = time.time()
        was_failure = failure

        time.sleep(max(0.0, args.interval - (time.time() - t0)))


# ----------------------------------------------------------------------------- web server
app = Flask(__name__)


def current_jpeg():
    with lock:
        if latest_frame is None:
            return None
        frame, dets, st = latest_frame.copy(), list(detections), dict(state)
    frame = draw(frame, dets, st)
    h, w = frame.shape[:2]
    if w > 960:                                           # keep the dashboard smooth
        frame = cv2.resize(frame, (960, int(h * 960 / w)))
    ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return buf.tobytes() if ok else None


@app.route("/video_feed")
def video_feed():
    def gen():
        while True:
            jpg = current_jpeg()
            if jpg:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            time.sleep(1 / 15)                            # ~15 fps per viewer
    return Response(gen(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/snapshot")
def snapshot():
    jpg = current_jpeg()
    return Response(jpg, mimetype="image/jpeg") if jpg else ("no frame yet", 503)


@app.route("/status")
def status():
    with lock:
        return jsonify(state)


@app.route("/")
def index():
    return '<body style="margin:0;background:#000"><img src="/video_feed" style="width:100%"></body>'


if __name__ == "__main__":
    threading.Thread(target=camera_loop, daemon=True).start()
    threading.Thread(target=detector_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=args.port, threaded=True)
