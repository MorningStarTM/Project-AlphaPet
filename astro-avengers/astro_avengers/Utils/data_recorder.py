import csv
import json
import os
import time
from datetime import datetime

import pygame


class DataRecorder:
    """
    Writes one folder per episode:

        <out_dir>/<task>_<timestamp>/
            trajectory.csv    per-frame observations + actions
            meta.json         command, task, seed, success, schema versions
            images/           optional 512x512 observation frames

    plus one row per episode in <out_dir>/index.csv, which is what a dataloader
    reads to select episodes (e.g. successes only) without opening every folder.

    The success flag is the point of the metadata: behaviour cloning over
    unfiltered human play learns the failures too, and failures are still worth
    keeping for later preference or reward modelling -- so they are recorded
    and labelled rather than thrown away.
    """

    BASE_FIELDS = [
        "episode_id", "task", "canonical", "command",
        "frame", "t_rel_sec", "dt_ms", "obs_img",
        "x", "y", "angle_deg",
        "left", "right", "forward", "backward", "shoot", "shield", "laser",
        "progress",
    ]

    def __init__(self, out_dir="data/trajectories", img_format="png",
                 save_every_n_frames=1, save_frames=True, obs_columns=None,
                 img_size=(512, 512)):
        self.out_dir = out_dir
        self.img_format = img_format
        self.save_every_n_frames = int(save_every_n_frames) if save_every_n_frames else 1
        self.save_frames = save_frames
        self.obs_columns = list(obs_columns or [])
        self.img_size = img_size

        os.makedirs(self.out_dir, exist_ok=True)
        self.reset()

    # ------------------------------------------------------------------ state
    def reset(self):
        self.command_text = ""
        self.task = ""
        self.canonical = ""
        self.seed = None
        self.episode_id = ""
        self.start_unix = 0.0
        self.rows = []
        self.frame_idx = 0
        self.episode_dir = ""
        self.images_dir = ""
        self.meta = {}

    def start_episode(self, command_text, task="", canonical="", seed=None,
                      action_buttons=None, obs_schema=None, extra_meta=None):
        self.reset()
        self.command_text = (command_text or "").strip()
        self.task = task or "episode"
        self.canonical = canonical or ""
        self.seed = seed
        self.start_unix = time.time()

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.episode_id = "%s_%s" % (self.task, stamp)
        episode_dir = os.path.join(self.out_dir, self.episode_id)
        suffix = 1
        while os.path.exists(episode_dir):  # two episodes within one second
            self.episode_id = "%s_%s_%d" % (self.task, stamp, suffix)
            episode_dir = os.path.join(self.out_dir, self.episode_id)
            suffix += 1

        self.episode_dir = episode_dir
        self.images_dir = os.path.join(self.episode_dir, "images")
        os.makedirs(self.images_dir if self.save_frames else self.episode_dir)

        self.meta = {
            "episode_id": self.episode_id,
            "task": self.task,
            "canonical_command": self.canonical,
            "command": self.command_text,
            "seed": seed,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "action_buttons": list(action_buttons or []),
            "obs_schema": obs_schema or {},
            "save_every_n_frames": self.save_every_n_frames,
            "frames_saved": bool(self.save_frames),
            "image_size": list(self.img_size),
        }
        if extra_meta:
            self.meta.update(extra_meta)

    # ----------------------------------------------------------------- fields
    @property
    def fieldnames(self):
        return self.BASE_FIELDS + self.obs_columns

    # ---------------------------------------------------------------- capture
    def _save_obs_image(self, screen, frame_idx):
        img_name = "%06d.%s" % (frame_idx, self.img_format)
        img_path = os.path.join(self.images_dir, img_name)
        small = pygame.transform.smoothscale(screen, self.img_size)
        pygame.image.save(small, img_path)
        rel_path = os.path.relpath(img_path, self.out_dir)
        # forward slashes so the CSV loads the same way on Windows and Linux
        return rel_path.replace(os.sep, "/")

    def record(self, screen, pet, action_vec, dt_ms, obs=None, progress=0.0):
        """One frame. `action_vec` is the multi-binary vector, same order as
        `meta["action_buttons"]`; `obs` is the structured observation dict."""
        self.frame_idx += 1
        t_rel = time.time() - self.start_unix

        def bit(i):
            return int(action_vec[i]) if len(action_vec) > i else 0

        obs_img = ""
        if self.save_frames and (self.frame_idx % self.save_every_n_frames) == 0:
            obs_img = self._save_obs_image(screen, self.frame_idx)

        row = {
            "episode_id": self.episode_id,
            "task": self.task,
            "canonical": self.canonical,
            "command": self.command_text,
            "frame": self.frame_idx,
            "t_rel_sec": "%.6f" % t_rel,
            "dt_ms": int(dt_ms),
            "obs_img": obs_img,
            "x": float(pet.x),
            "y": float(pet.y),
            "angle_deg": float(pet.angle),
            "left": bit(0),
            "right": bit(1),
            "forward": bit(2),
            "backward": bit(3),
            "shoot": bit(4),
            "shield": bit(5),
            "laser": bit(6),
            "progress": "%.4f" % float(progress),
        }
        if obs:
            for name in self.obs_columns:
                row[name] = "%.6f" % float(obs.get(name, 0.0))
        self.rows.append(row)

    # ------------------------------------------------------------------ write
    def finish(self, success=None, reason="", duration_sec=None):
        """Write trajectory.csv, meta.json and the index row. Returns the CSV path."""
        if not self.rows:
            self.discard()
            return None

        csv_path = os.path.join(self.episode_dir, "trajectory.csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=self.fieldnames)
            writer.writeheader()
            writer.writerows(self.rows)

        self.meta.update({
            "success": None if success is None else bool(success),
            "termination_reason": reason,
            "frames": len(self.rows),
            "duration_sec": round(duration_sec if duration_sec is not None
                                  else (time.time() - self.start_unix), 3),
            "csv": "trajectory.csv",
        })
        with open(os.path.join(self.episode_dir, "meta.json"), "w",
                  encoding="utf-8") as handle:
            json.dump(self.meta, handle, indent=2)

        self._append_index(csv_path)
        return csv_path

    def save_csv(self):
        """Back-compat alias for callers that just want the rows on disk."""
        return self.finish(success=None, reason="manual")

    def discard(self):
        """Drop an aborted episode, including any frames already written."""
        import shutil
        if self.episode_dir and os.path.isdir(self.episode_dir):
            shutil.rmtree(self.episode_dir, ignore_errors=True)
        self.reset()

    def _append_index(self, csv_path):
        index_path = os.path.join(self.out_dir, "index.csv")
        fields = ["episode_id", "task", "canonical", "command", "seed",
                  "success", "termination_reason", "frames", "duration_sec", "path"]
        exists = os.path.exists(index_path)
        with open(index_path, "a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            if not exists:
                writer.writeheader()
            writer.writerow({
                "episode_id": self.meta.get("episode_id", ""),
                "task": self.meta.get("task", ""),
                "canonical": self.meta.get("canonical_command", ""),
                "command": self.meta.get("command", ""),
                "seed": self.meta.get("seed", ""),
                "success": self.meta.get("success", ""),
                "termination_reason": self.meta.get("termination_reason", ""),
                "frames": self.meta.get("frames", 0),
                "duration_sec": self.meta.get("duration_sec", 0),
                "path": os.path.relpath(csv_path, self.out_dir).replace(os.sep, "/"),
            })
