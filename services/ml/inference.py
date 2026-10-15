"""
inference.py — PyTorch EfficientNet-B4 Model Loader and Predictor.

Recreates the exact model architecture from the training notebook:
- torchvision.models.efficientnet_b4
- Classifier replaced with:
    nn.Sequential(
        nn.Dropout(p=0.4, inplace=True),
        nn.Linear(num_features, 5)
    )
- Input resized to (380, 380), normalized with ImageNet statistics
- Singleton model kept in memory across requests
"""

import os
import io
import json
import torch
import torch.nn as nn
from torchvision import transforms
from torchvision.models import efficientnet_b4
from PIL import Image
from typing import Dict, Any, Tuple

from ml_config import (
    MODEL_PATH,
    IMAGE_SIZE,
    NORMALIZE_MEAN,
    NORMALIZE_STD,
    CLASS_LABELS,
    REFERABLE_CLASSES,
)


def build_transforms() -> transforms.Compose:
    """RGB resize and ImageNet normalization. This is the classifier contract."""
    return transforms.Compose([
        transforms.Resize(IMAGE_SIZE),
        transforms.ToTensor(),
        transforms.Normalize(mean=NORMALIZE_MEAN, std=NORMALIZE_STD),
    ])


def build_classifier() -> nn.Module:
    """EfficientNet-B4 with Dropout(0.4) and a 5-logit head. No pretrained weights."""
    model = efficientnet_b4(weights=None)
    num_features = model.classifier[1].in_features
    model.classifier = nn.Sequential(
        nn.Dropout(p=0.4, inplace=True),
        nn.Linear(num_features, 5),
    )
    return model


from gradcam import explain
from safety import finite, sha256_file


def validate_model_metadata(model_path: str, checkpoint_hash: str) -> Dict[str, Any]:
    """Verify the sidecar contract before accepting a deployed checkpoint."""
    metadata_path = os.path.splitext(model_path)[0] + ".meta.json"
    if not os.path.isfile(metadata_path):
        raise FileNotFoundError(
            f"Model metadata not found at: {metadata_path}. "
            "Deploy the checkpoint together with its .meta.json provenance file."
        )
    with open(metadata_path, encoding="utf-8") as stream:
        metadata = json.load(stream)

    if metadata.get("checkpointSha256") != checkpoint_hash:
        raise RuntimeError("Checkpoint SHA-256 does not match its metadata.")

    contract = metadata.get("contract")
    expected_preprocessing = {
        "size": list(IMAGE_SIZE),
        "mean": NORMALIZE_MEAN,
        "std": NORMALIZE_STD,
    }
    if not isinstance(contract, dict):
        raise RuntimeError("Model metadata is missing its inference contract.")
    if contract.get("architecture") != "efficientnet_b4 Dropout(0.4)+Linear(1792, 5)":
        raise RuntimeError("Model architecture does not match the inference service.")
    if contract.get("preprocessing") != expected_preprocessing:
        raise RuntimeError("Model preprocessing does not match the inference service.")
    if metadata.get("grades") != [CLASS_LABELS[index] for index in range(5)]:
        raise RuntimeError("Model class order does not match the application grade mapping.")
    return metadata


class DRInferenceEngine:
    """Singleton Inference Engine for Diabetic Retinopathy Classification."""

    def __init__(self, model_path: str = MODEL_PATH):
        self.model_path = model_path
        self.device = self._select_device()
        self.transform = self._build_transforms()
        self.model = None
        self._load_model()

    def _select_device(self) -> torch.device:
        """Select CUDA if available, MPS for Apple Silicon (if supported), else CPU."""
        if os.getenv('ML_DEVICE') == 'cpu':
            return torch.device('cpu')
        if torch.cuda.is_available():
            device = torch.device("cuda")
        elif torch.backends.mps.is_available():
            device = torch.device("mps")
        else:
            device = torch.device("cpu")
        return device

    def _build_transforms(self) -> transforms.Compose:
        """Preprocessing pipeline matching the training pipeline exactly."""
        return build_transforms()

    def _load_model(self) -> None:
        """Construct the EfficientNet-B4 architecture and load state_dict."""
        if not os.path.exists(self.model_path):
            raise FileNotFoundError(
                f"Model checkpoint not found at: {self.model_path}. "
                f"Please ensure robust_efficientnet_b4_dr.pth is in the models/ directory."
            )

        print(f"Loading EfficientNet-B4 architecture on {self.device}...")
        model = build_classifier()

        # Load weights
        print(f"Loading state_dict from: {self.model_path}...")
        checkpoint_hash = sha256_file(self.model_path)
        self.model_metadata = validate_model_metadata(self.model_path, checkpoint_hash)
        state_dict = torch.load(self.model_path, map_location=self.device, weights_only=True)
        if sha256_file(self.model_path) != checkpoint_hash:
            raise RuntimeError('Checkpoint changed while loading; retry with an immutable artifact')
        if isinstance(state_dict, dict) and 'state_dict' in state_dict:
            state_dict = state_dict['state_dict']
        missing_keys, unexpected_keys = model.load_state_dict(state_dict)

        if missing_keys or unexpected_keys:
            print(f"Warning - missing keys: {missing_keys}, unexpected keys: {unexpected_keys}")

        model = model.to(self.device)
        model.eval()
        self.model = model
        self.checkpoint_hash = checkpoint_hash
        self.model_version = 'efficientnet-b4:' + self.checkpoint_hash

        print("-" * 53)
        print("  RetinaCare AI - EfficientNet-B4 loaded")
        print("  Classes    : 5 (0 No DR, 1 Mild, 2 Moderate, 3 Severe, 4 Proliferative)")
        print(f"  Input size : {IMAGE_SIZE[0]}x{IMAGE_SIZE[1]}")
        print(f"  Device     : {self.device}")
        print(f"  Model Path : {self.model_path}")
        print("-" * 53)

    def predict(self, image_bytes: bytes) -> Dict[str, Any]:
        """
        Run inference on raw image bytes.
        
        Returns:
            Dict containing predicted class, label, confidence, all class probabilities,
            referable status, and referable probability.
        """
        if self.model is None:
            raise RuntimeError("Model is not initialized.")

        # 1. Load image and convert to RGB
        try:
            pil_image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        except Exception as e:
            raise ValueError(f"Failed to decode image file: {str(e)}")

        # 2. Apply preprocessing transform
        tensor_image = self.transform(pil_image)  # Shape: (3, 380, 380)
        tensor_batch = tensor_image.unsqueeze(0).to(self.device)  # Shape: (1, 3, 380, 380)

        # 3. Model inference with torch.no_grad()
        with torch.no_grad():
            logits = self.model(tensor_batch)
            finite(logits, 'logits', shape=(1, 5))
            probabilities = torch.softmax(logits, dim=1).squeeze(0)
            finite(probabilities, "probabilities", shape=(5,), probability=True, normalized=True)

        # 4. Extract metrics
        probs_list = probabilities.cpu().tolist()
        predicted_class_idx = int(torch.argmax(probabilities).item())
        confidence = float(probs_list[predicted_class_idx])

        # Class probabilities mapping
        class_probabilities = {
            str(idx): float(prob)
            for idx, prob in enumerate(probs_list)
        }

        # Referable calculation (Classes 2, 3, 4)
        is_referable = predicted_class_idx in REFERABLE_CLASSES
        referable_prob = sum(probs_list[cls_idx] for cls_idx in REFERABLE_CLASSES)

        return {
            "predictedClass": predicted_class_idx,
            "predictedLabel": CLASS_LABELS.get(predicted_class_idx, "Unknown"),
            "confidence": confidence,
            "classProbabilities": class_probabilities,
            "referable": is_referable,
            "referableProbability": referable_prob,
            "imageMetadata": {
                "originalFormat": pil_image.format if hasattr(pil_image, "format") else "RGB",
                "originalWidth": pil_image.width,
                "originalHeight": pil_image.height,
            },
            "disclaimer": "AI prediction is a screening aid and requires doctor review.",
            "modelVersion": self.model_version,
            "checkpointSha256": self.checkpoint_hash,
            "calibrated": False,
        }


# Singleton engine instance
engine: DRInferenceEngine = None


def get_inference_engine() -> DRInferenceEngine:
    global engine
    if engine is None:
        engine = DRInferenceEngine()
    return engine
