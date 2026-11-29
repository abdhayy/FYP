# Spaghetti failure detection

Uses the GoPro feed to detect spaghetti failures with a YOLO model trained on the Roboflow
dataset [3d-printing-failure / spaghetti-3d](https://universe.roboflow.com/3d-printing-failure/spaghetti-3d).

```
GoPro (USB webcam) ──► gopro_detect.py ──► /video_feed (video with boxes) ──► Node-RED "Live Camera"
                         (YOLO model)  ──► MQTT ainaa/ender3/failure      ──► Node-RED "AI Failure Detection" + popup
                                       ──► OctoPrint pause (optional, --pause-print)
                                       ──► failures/*.jpg (snapshot of every confirmed failure)
```

## 1. Train the model (Google Colab, free GPU)
1. Open https://colab.research.google.com → **Upload** → `train_spaghetti_colab.ipynb`.
2. **Runtime → Change runtime type → T4 GPU**.
3. Run the cells top to bottom. You'll need your Roboflow API key and the dataset version number.
4. The last cell downloads `best.pt`. Put it in this `detection` folder.

### Or train on your own PC
Download the dataset from Roboflow in **YOLOv8** format, extract it, then:
```
pip install -r requirements.txt
python train_local.py --data "C:\path\to\extracted\dataset"
```
This uses your NVIDIA GPU if you have one and the CPU otherwise. On a CPU, try `--epochs 30` first.
When it finishes, `best.pt` is copied into this folder and precision, recall and mAP are printed.

## 2. Run detection on the PC
```
pip install -r requirements.txt
python gopro_detect.py --source 1
```
`--source` is the GoPro camera index (use `find_camera.py` to find it), or a video file to test with.
Stop `gopro_stream.py` first, because this script replaces it and uses the same port, 5050.

Check http://localhost:5050 for the video with boxes and http://localhost:5050/status for the latest result.

## 3. How a failure is decided
- The model checks a frame every 0.5 s (`--interval`).
- A detection counts if its confidence is ≥ 0.5 (`--conf`).
- **FAILURE** is raised only when ≥ 7 of the last 10 checks found spaghetti (`--votes`, `--window`).
  One bad frame can't trigger an alarm.
- Status values: `OK` (nothing seen), `WARNING` (some recent detections), `FAILURE` (confirmed).

## 4. Options
| Option | Default | Meaning |
|---|---|---|
| `--source` | `0` | camera index, video file or stream URL |
| `--model` | `best.pt` | trained weights |
| `--conf` | `0.5` | minimum detection confidence |
| `--window` / `--votes` | `10` / `7` | failure needs `votes` of the last `window` checks |
| `--interval` | `0.5` | seconds between checks |
| `--classes` | all | class names that count as failure, e.g. `--classes spaghetti` |
| `--topic` | `ainaa/ender3/failure` | MQTT topic for Node-RED |
| `--pause-print` | off | pause OctoPrint when a failure is confirmed |

To pause OctoPrint, set your API key as an environment variable, not in the code:
```
$env:OCTOPRINT_API_KEY = "your-key"
python gopro_detect.py --source 1 --pause-print
```

## 5. Improving accuracy on your printer
The Roboflow images come from other printers and cameras. For your report, test on **your own** GoPro
recordings, e.g. `python gopro_detect.py --source my_print.mp4`. If you get false alarms or misses:
- Add 100–300 of your own GoPro frames to the dataset (fork it in Roboflow), including normal prints with no
  labels, then retrain.
- Use GoPro **Linear** lens mode, a fixed camera position and steady lighting.
- Raise `--conf` or `--votes` to reduce false alarms, or lower them to catch failures sooner.
