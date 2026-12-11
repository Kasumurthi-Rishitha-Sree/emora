# Voice emotion model (5 classes: angry, fear, happy, neutral, sad)

This folder turns the frequency-feature experiment into a model EMORA can use.
Until step 1 passes, the app keeps showing **"voice emotion model not available"**.

## Why there are steps to run on your machine

The model was trained on 44 "original" acoustic features from `combined_features_44.csv`.
The script that computed them is missing. At prediction time the app must compute the
**exact same** 44 numbers from a user's recording, or the model's output is meaningless.
`verify_features.py` recovers the settings by trying candidates on the original RAVDESS /
CREMA-D recordings and comparing every value with the CSV. It only passes if all 44 features
match. The frequency features (spectral, formants, HNR) use your original code unchanged.

## Results measured so far (honest numbers)

Held-out **Test** split (1,404 recordings, 24 speakers never seen in training), 44-feature model,
4 training runs with different seeds: **accuracy 53.9–54.6 %, macro F1 0.527–0.537**.

| class | F1 (seed 42) |
|---|---|
| angry | 0.70 |
| sad | 0.57 |
| neutral | 0.52 |
| fear | 0.48 |
| happy | 0.38 |

The 61.6 % reported earlier was the cross-validation estimate on the training speakers. On
unseen speakers the model does worse. The "+ frequency features" version (62.5 % in
cross-validation) has **not** been tested on the Test split yet, because its Test features must
be computed from the audio (step 2). Real users recorded on laptop microphones will probably
score lower still, since all training audio is studio-recorded acted speech.

## Steps (on the computer that has the audio, e.g. the D:\rishi_prem folder)

```bash
cd emora
python -m venv .venv-ml && source .venv-ml/bin/activate   # Windows: .venv-ml\Scripts\activate
pip install -r backend/requirements-ml.txt pandas scikit-learn

# 1. Recover + verify the 44-feature extraction (10-30 minutes)
python ml/voice/verify_features.py --csv combined_features_44.csv --audio-root "D:/rishi_prem" --out ml/voice/artifacts
#    -> "VERIFIED" (exit 0) or "NOT VERIFIED" with the features that could not be reproduced

# 2. Train the final model, test it once on the Test speakers, export it
python ml/voice/train_export.py --features-csv combined_features_44.csv \
    --split-csv speaker_independent_split_corrected.csv \
    --feature-set original_plus_frequency \
    --freq-cache frequency_feature_results/frequency_features_cache.csv \
    --audio-root "D:/rishi_prem" \
    --verification ml/voice/artifacts/feature_verification.json --out ml/voice/artifacts
#    (use --feature-set original44 to compare; pick whichever scores better on Test)
```

## Using the already-trained 60-feature model (`emora_voice_emotion_mlp_60.pt`)

This model (44 base + 16 frequency features, trained on the 5,630 Train recordings, Test untouched)
can be used directly, without retraining. `import_trained_model.py` converts it and checks it:

- Its scaler was fit on exactly the Train partition (checked: means match to 1e-8).
- The 44 base feature names match `combined_features_44.csv`.
- Its 16 frequency features are the same as ours in a **different order** (formants first). The
  app builds the input by feature name, so this is handled; a test covers it.
- On the Train recordings it scores 81.5 % accuracy. That is **not** a quality measure (it has seen
  them). The real number comes from the Test split in the command below.

```bash
# 1. Verify the 44-feature extraction (same as step 1 above), then:
python ml/voice/import_trained_model.py \
    --checkpoint emora_voice_emotion_mlp_60.pt --scaler emora_voice_emotion_scaler.joblib \
    --feature-order feature_order.json --metadata model_metadata.json \
    --verification ml/voice/artifacts/feature_verification.json \
    --features-csv combined_features_44.csv --split-csv speaker_independent_split_corrected.csv \
    --frequency-cache frequency_features_cache.csv --audio-root "D:/rishi_prem" \
    --out ml/voice/artifacts
#    -> prints Test accuracy / macro F1 / per-class results and writes the export
```

## Turning it on in EMORA

Copy `voice_model.npz` and `voice_model_meta.json` to the server and set:

```
VOICE_EMOTION_ADAPTER=app.adapters.voice_mlp:create
VOICE_MODEL_DIR=/path/to/artifacts
```

The backend **refuses to load** an export without a passed verification. It runs the model with
numpy (no PyTorch on the server). It reports recordings that are too short, silent or unvoiced
as "low quality" instead of guessing. In the combined assessment, voice has a lower base weight
(0.3) than the face model and is weighted further by its confidence.

## If verification fails

The report (`feature_verification.json`) lists which features could not be reproduced. Then
either find the original extraction script, or retrain the model on features computed by
`backend/app/adapters/voice_features.py` (same model and recipe, a new and fully reproducible
feature set). Do not deploy a model whose features cannot be reproduced.
