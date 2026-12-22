"""Export a locally trained trusted synthetic field model for JS inference."""
import json
from pathlib import Path
import numpy as np
from models.train_model import load_or_train_model

def main():
    bundle = load_or_train_model()
    metadata = bundle["metadata"]
    if metadata["training_source"] != "synthetic":
        raise ValueError("The public demo portal must use the synthetic model")
    pipeline = bundle["pipeline"]
    scaler, model = pipeline["scaler"], pipeline["model"]
    if model.activation != "relu" or model.out_activation_ != "identity":
        raise ValueError("Unsupported inference architecture")
    out = Path(__file__).resolve().parents[2] / "docs"
    out.mkdir(exist_ok=True)
    exported = {"metadata": metadata, "mean": scaler.mean_.tolist(),
                "scale": scaler.scale_.tolist(), "layers": [
        {"weights": w.tolist(), "bias": b.tolist()}
        for w, b in zip(model.coefs_, model.intercepts_)]}
    examples = [
        [.57,.8,.13,.47,.23,28,34,22,850,65,72,18.5,30,40,30,1.2,6.5,1.35],
        [.72,.88,.09,.58,.35,27,33,21,1150,88,78,21,24,45,31,2.1,6.8,1.25],
        [.35,.55,.17,.29,.14,33,39,27,350,28,57,16,41,35,24,.6,7.8,1.55],
    ]
    scenarios = [{"features": dict(zip(metadata["features"], row)),
                  "expected": float(pipeline.predict(np.array([row], dtype=np.float32))[0])}
                 for row in examples]
    (out/"model.json").write_text(json.dumps(exported,separators=(",",":")))
    (out/"scenarios.json").write_text(json.dumps(scenarios))
    print("Exported synthetic model and parity fixtures to docs/")

if __name__ == "__main__":
    main()
