# Traffic Monitoring System

A computer-vision project that watches traffic video, **counts vehicles** and **estimates their speed**.
If a vehicle goes faster than the speed limit, it is flagged as a **speed violation**.

It uses **YOLOv8** (object detection) to find cars, motorcycles, buses and trucks, and a simple
**centroid tracker** to give every vehicle its own ID as it moves through the video.

## Features

- Detects cars, motorcycles, buses and trucks with YOLOv8
- Tracks each vehicle with a unique ID (Euclidean distance tracker)
- Counts vehicles passing through the monitored zone
- Estimates speed in km/h and shows it on the video
- Shows a "Speed limit violated!" warning when a vehicle is over the limit
- Includes a small desktop window (`launcher.py`) to run any sample and see count, speeds and violations live

## Project structure

```
traffic-monitoring-system-using-yolov8/
├── launcher.py        # Simple window to run the samples
├── requirements.txt   # Python packages needed
├── Sample-1/
│   ├── test.py        # Main program: detection + counting + speed
│   ├── Play.py        # Helper: play the video and print mouse coordinates
│   ├── tracker.py     # Vehicle tracker (assigns IDs)
│   ├── coco.txt       # Names of the 80 classes YOLO knows
│   ├── yolov8s.pt     # Pre-trained YOLOv8 small model
│   └── Videos/        # Sample traffic video(s)
├── Sample-2/          # Same layout, different video / zones
└── Sample-3/          # Same layout, different video / zones
```

## How it works

1. Each video frame is resized to 1020 x 500 (every 3rd frame is processed to run faster).
2. YOLOv8 detects objects; only car, motorcycle, bus and truck are kept.
3. The tracker gives each vehicle an ID by matching its centre point to the previous frame.
4. Two zones (polygons) are drawn across the road. The time a vehicle takes to travel from one
   zone to the other is measured.
5. Speed is calculated as:

   ```
   speed (km/h) = (distance between zones in metres / time taken in seconds) x 3.6
   ```

   The distance is set in `test.py` (`dist = 45`).
6. If `speed >= speed_limit`, the violation warning is shown.

## Requirements

- Python 3.11 or 3.12
- Windows, macOS or Linux
- Packages: `ultralytics`, `opencv-python`, `pandas`, `numpy`
  (`tkinter`, used by the launcher, comes with the standard Python installer)

## Installation

```bash
# 1. Download the project
git clone https://github.com/Yashwanth678/traffic-monitoring-system-using-yolov8.git
cd traffic-monitoring-system-using-yolov8

# 2. (Recommended) create a virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

# 3. Install the packages
pip install -r requirements.txt
```

## Usage

### Option A - Launcher window (easiest)

```bash
python launcher.py
```

Pick a sample, set the speed limit, then click **Run detection (test.py)**.
Press **Esc** in the video window to close it, or click **Stop** in the launcher.

### Option B - Run a sample directly

```bash
cd Sample-1
python test.py
```

### Finding zone coordinates for your own video

The zones (`area` and `area2` in `test.py`) depend on your camera angle.
Run `Play.py`, move the mouse over the video and read the `[x, y]` values printed in the terminal,
then put those points into `test.py`.

## Configuration

Edit these lines in `test.py`:

| Setting | Meaning |
|---|---|
| `speed_limit = 120` | Speed limit in km/h |
| `dist = 45` | Real-world distance between the two zones, in metres |
| `area`, `area2` | Corner points of the two zones |
| `count % 3` | Process every Nth frame (higher = faster, less accurate) |
| `dist < 55` (in `tracker.py`) | How close a vehicle must be to its last position to keep the same ID |

## Known limitations

- Speed is measured with the computer's clock, so it depends on how fast your PC processes the video.
  It is an estimate, not an exact value.
- The zones and the 45 m distance must be adjusted for each camera / video.
- Simple tracker: vehicles that cross paths or overlap closely can swap IDs.

## Tech stack

Python - OpenCV - Ultralytics YOLOv8 - NumPy - Pandas - Tkinter

## Credits

- [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics) for the detection model
- COCO dataset class names (`coco.txt`)
- Add the name / link of the original tutorial or project you based this on, if any

## License

Add a license here (for example MIT). Note that Ultralytics YOLOv8 is released under AGPL-3.0.

## Author

**Yashwanth** - [GitHub](https://github.com/Yashwanth678)
