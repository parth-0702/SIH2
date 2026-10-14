# generate_loss_graph.py

import json
from pathlib import Path

import matplotlib.pyplot as plt


METADATA_FILE = Path(
    "services/ml/models/robust_efficientnet_b4_dr.meta.json"
)
OUTPUT_FILE = Path("output/loss-vs-epoch.png")


def main():
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    history = metadata["history"]

    epochs = [record["epoch"] for record in history]
    training_loss = [record["train"]["loss"] for record in history]
    validation_loss = [record["validation"]["loss"] for record in history]

    selected_epoch = metadata.get("bestEpoch")
    minimum_validation_index = min(
        range(len(validation_loss)),
        key=validation_loss.__getitem__,
    )
    minimum_validation_epoch = epochs[minimum_validation_index]
    minimum_validation_loss = validation_loss[minimum_validation_index]

    plt.style.use("seaborn-v0_8-whitegrid")

    figure, axis = plt.subplots(figsize=(12, 7), dpi=160)
    figure.patch.set_facecolor("#f7fbfa")
    axis.set_facecolor("#ffffff")

    axis.plot(
        epochs,
        training_loss,
        color="#2b8c82",
        linewidth=3,
        marker="o",
        markersize=5,
        label="Training loss",
    )

    axis.plot(
        epochs,
        validation_loss,
        color="#d4802f",
        linewidth=3,
        marker="s",
        markersize=5,
        label="Validation loss",
    )

    if selected_epoch is not None:
        selected_loss = validation_loss[epochs.index(selected_epoch)]

        axis.axvline(
            selected_epoch,
            color="#6b7f7c",
            linestyle="--",
            linewidth=1.5,
        )

        axis.annotate(
            f"Selected checkpoint: epoch {selected_epoch}\n"
            "(validation macro F1)",
            xy=(selected_epoch, selected_loss),
            xytext=(selected_epoch - 7, selected_loss + 0.22),
            arrowprops={
                "arrowstyle": "->",
                "color": "#6b7f7c",
            },
            fontsize=10,
            color="#344b48",
        )

    axis.scatter(
        minimum_validation_epoch,
        minimum_validation_loss,
        s=110,
        color="#d4802f",
        edgecolor="white",
        linewidth=2,
        zorder=5,
    )

    axis.annotate(
        f"Lowest validation loss: {minimum_validation_loss:.3f}\n"
        f"Epoch {minimum_validation_epoch}",
        xy=(minimum_validation_epoch, minimum_validation_loss),
        xytext=(
            minimum_validation_epoch - 6,
            minimum_validation_loss + 0.17,
        ),
        arrowprops={
            "arrowstyle": "->",
            "color": "#d4802f",
        },
        fontsize=10,
        color="#74451f",
    )

    axis.set_title(
        "EfficientNet-B4 DR Model — Loss vs Epoch",
        fontsize=20,
        fontweight="bold",
        color="#173d39",
        pad=18,
    )
    axis.set_xlabel("Epoch", fontsize=12)
    axis.set_ylabel("Cross-entropy loss", fontsize=12)
    axis.set_xticks(epochs)

    axis.grid(color="#dce9e7", linewidth=0.8)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    axis.legend(frameon=False, fontsize=11)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    figure.tight_layout()
    figure.savefig(
        OUTPUT_FILE,
        bbox_inches="tight",
        facecolor=figure.get_facecolor(),
    )
    plt.close(figure)

    print(f"Graph saved to: {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    main()