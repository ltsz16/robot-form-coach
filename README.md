# FormCoach

Two-camera lifting form coach. Pick an exercise, see the side and front camera feeds
side by side with joint lines drawn on you, and get a red flash plus a plain-English
correction when your form breaks down. Reps are counted on screen (not saved).

Phase 1 lifts: **deadlift, trap bar deadlift, squat, bench press, dumbbell curl**.

## Download

Get the newest version from the [Releases page](https://github.com/ltsz16/robot-form-coach/releases/latest).
Python isn't needed.

| System | File | Install |
|---|---|---|
| Windows 10/11 (64-bit) | `FormCoach-Windows-Setup.exe` | Run it. No administrator rights needed. |
| Mac (Apple silicon) | `FormCoach-macOS.dmg` | Open it and drag FormCoach to Applications. |
| Linux (64-bit) | `FormCoach-Linux.tar.gz` | Extract it and run `FormCoach/FormCoach`. |

The app isn't code-signed, so the first launch shows a warning:

- **Windows:** choose **More info**, then **Run anyway**.
- **Mac:** try to open it once, then go to **System Settings > Privacy & Security** and
  choose **Open Anyway**. Allow camera access when asked, then restart the app.

To update, install the new version over the old one. Settings and the app's log are in
`.formcoach` in your home folder.

## Run from source

Python 3.10–3.12 recommended (check that MediaPipe publishes a wheel for your version).

```
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python run.py
```

The pose model (~10 MB) downloads once to `~/.formcoach/models` on first Start. The
installed app already includes it; the lite and heavy models are downloaded when chosen.

Options: `python run.py --side 0 --front 1 --model lite|full|heavy --fullscreen`.
`--side` / `--front` also accept a video file path, which is handy for testing rules
against recorded lifts.

## Camera setup

| Camera | Where | Notes |
|---|---|---|
| Side | Square to your side, hip height, 2.5–3.5 m away | Whole body **including feet** in frame |
| Front | Facing you, hip–chest height | For bench: at the foot of the bench, raised |

Either body side can face the side camera; the app detects which. Even lighting and
clothing that contrasts with the background help tracking a lot. If the feeds are the
wrong way round, press **Swap cameras**.

## What is checked

| Lift | Side camera | Front camera |
|---|---|---|
| Deadlift | bar drifting off mid-foot, back rounding, hips rising before chest, lean-back at lockout, hips too low | knees caving, uneven shoulders, hip shift |
| Trap bar deadlift | handles off mid-foot, back rounding, hips rising first, chest dropping, lean-back | same |
| Squat | depth, chest dropping, hips rising first, heels lifting, back rounding, balance over mid-foot | same |
| Bench press | forearms not vertical, bar toward neck / too low, hips off bench, lockout position, partial reps | bar tilt, wrists not over elbows, elbow flare |
| Dumbbell curl | elbow drift, body swing, short range of motion | elbows flaring, shrugging, side lean |

Red = error (screen flashes). Amber = cue. Faulty joints turn red on the overlay.
Green = good form, shown only while you are lifting and the joints it needs are in view.
Before that the banner says what is out of the picture, or that you're ready to start.
Checks begin once the side camera has seen you in the start position (standing tall, or
arms locked out on bench), so get set after pressing Start rather than before.
The dashed vertical line in the side view is the mid-foot plumb line.

## Layout

```
formcoach/
  pose.py        MediaPipe PoseLandmarker wrapper + model download
  capture.py     one capture+pose thread per camera
  coach.py       engine: analyzer + alert debouncing (no GUI)
  reps.py        hysteresis rep counter
  feedback.py    Issue / severity / debounce
  overlay.py     skeleton, guide lines, flash
  exercises/     one file per lift; thresholds are class constants at the top
  ui/            PySide6 window
tests/           synthetic stick-figure reps for every rule:  pytest
```

**Tuning:** every threshold is a named class constant (e.g. `Squat.MAX_LEAN`,
`Deadlift.BAR_DRIFT`). **Adding a lift:** subclass `ExerciseAnalyzer` and register it
in `exercises/__init__.py`.

## Publishing a new version

1. On GitHub, open **Actions > Build app > Run workflow**, on `main`.
2. Type the version number, such as `0.2.0`, and run it.

GitHub runs the tests, builds all three downloads, starts each packaged app to check it
works, and only then publishes the release. Every pull request is built the same way without
publishing; its files are under **Artifacts** on the run's page.

## Limitations

- Pose tracking gives shoulder and hip points but nothing along the spine, so "back
  rounding" is inferred from the shoulder–hip distance shortening. Treat it as a prompt
  to check, not a measurement.
- Plates, racks and the bench can hide joints; tracking a lying lifter (bench) is the
  least reliable case. The app skips a check rather than guess when a joint isn't visible.
- Bar position is inferred from the wrists.
- Deadlift reps count only if the hands get down to about knee level and the arms stay
  straight on the way up. Standing up empty-handed with straight, hanging arms looks the
  same to the cameras as a pull and still counts. If plates hide your hands, the rep is
  counted. Rack or block pulls from above the knee need a higher `Deadlift.GRIP_HEIGHT`.
- Thresholds are sensible starting points from coaching norms, not calibrated to your
  build or style (e.g. low-bar squatters lean more). Expect to tune them.
- This is a training aid, not a substitute for a qualified coach or medical advice.
