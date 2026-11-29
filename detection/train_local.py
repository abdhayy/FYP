"""
Train the spaghetti detector on your own PC (alternative to the Colab notebook).

    python train_local.py --data "C:\\Users\\User\\Downloads\\spaghetti-3d"            # folder you extracted
    python train_local.py --data "C:\\...\\spaghetti-3d" --epochs 50 --model yolo11s.pt

When it finishes, best.pt is copied next to this script, ready for gopro_detect.py.
"""
import argparse, glob, os, shutil, sys, time

import yaml

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True, help="extracted Roboflow dataset folder (the one containing data.yaml)")
    p.add_argument("--model", default="yolo11n.pt", help="yolo11n.pt (fast) or yolo11s.pt (more accurate, slower)")
    p.add_argument("--epochs", type=int, default=100)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--batch", type=int, default=-1, help="-1 = automatic on GPU (16 on CPU)")
    p.add_argument("--device", default="", help="'' = auto, 0 = first GPU, cpu = force CPU")
    p.add_argument("--workers", type=int, default=2, help="data loader workers (keep low on Windows)")
    args = p.parse_args()

    # ------------------------------------------------------------------ 1. find and check the dataset
    root = os.path.abspath(args.data)
    found = glob.glob(os.path.join(root, "**", "data.yaml"), recursive=True)
    if not found:
        return sys.exit(f"No data.yaml found inside {root}. Point --data at the extracted dataset folder.")
    root = os.path.dirname(found[0])
    cfg = yaml.safe_load(open(found[0], encoding="utf-8"))

    # Roboflow writes relative paths like ../train/images; rewrite them as absolute paths
    splits = {}
    for key, folder in [("train", "train"), ("val", "valid"), ("test", "test")]:
        d = os.path.join(root, folder, "images")
        if os.path.isdir(d):
            splits[key] = d
    if "train" not in splits:
        return sys.exit(f"Expected {os.path.join(root, 'train', 'images')} - is this a YOLO-format export?")
    if "val" not in splits:                                   # some exports have no valid split
        splits["val"] = splits.get("test", splits["train"])
        print("WARNING: no 'valid' folder - validating on", splits["val"])

    names = cfg["names"]
    cfg_local = {"path": root, "names": names, "nc": len(names), **splits}
    local_yaml = os.path.join(root, "data_local.yaml")
    yaml.safe_dump(cfg_local, open(local_yaml, "w", encoding="utf-8"), allow_unicode=True)

    print("Dataset :", root)
    print("Classes :", names)
    for k, d in splits.items():
        n_img = len(glob.glob(os.path.join(d, "*")))
        n_lbl = len(glob.glob(os.path.join(os.path.dirname(d), "labels", "*.txt")))
        print(f"  {k:5s}: {n_img} images, {n_lbl} label files")

    # ------------------------------------------------------------------ 2. pick CPU / GPU
    import torch
    from ultralytics import YOLO

    device = args.device or (0 if torch.cuda.is_available() else "cpu")
    if device == "cpu":
        print("\nTraining on CPU (no NVIDIA GPU found). This is slow - try --epochs 30 first.")
        batch = 16 if args.batch == -1 else args.batch
    else:
        print("\nTraining on GPU:", torch.cuda.get_device_name(int(device)))
        batch = args.batch

    # ------------------------------------------------------------------ 3. train
    t0 = time.time()
    model = YOLO(args.model)
    model.train(data=local_yaml, epochs=args.epochs, imgsz=args.imgsz, batch=batch, device=device,
                workers=args.workers, patience=25, project=os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs"),
                name="spaghetti", exist_ok=True, plots=True)

    # ------------------------------------------------------------------ 4. evaluate + copy best.pt
    run_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "runs", "spaghetti")
    best_pt = os.path.join(run_dir, "weights", "best.pt")
    best = YOLO(best_pt)
    split = "test" if "test" in splits else "val"
    m = best.val(data=local_yaml, split=split, imgsz=args.imgsz, device=device, workers=args.workers,
                 project=os.path.join(run_dir, "eval"), name=split, exist_ok=True)

    dest = os.path.join(os.path.dirname(os.path.abspath(__file__)), "best.pt")
    shutil.copy(best_pt, dest)
    print("\n================ RESULT ================")
    print(f"Evaluated on : {split} split")
    print(f"Precision    : {m.box.mp:.3f}")
    print(f"Recall       : {m.box.mr:.3f}")
    print(f"mAP50        : {m.box.map50:.3f}")
    print(f"mAP50-95     : {m.box.map:.3f}")
    print(f"Training time: {(time.time() - t0) / 60:.1f} min")
    print("Model saved  :", dest)
    print("Charts       :", run_dir, "(results.png, confusion_matrix.png, BoxPR_curve.png)")


if __name__ == "__main__":      # required on Windows (data loader starts sub-processes)
    main()
