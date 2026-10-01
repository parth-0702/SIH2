"""Optional predicted-class Grad-CAM, independent of the web application."""
import numpy as np
from safety import finite


def render_attention_overlay(cam, size=(380, 380)):
    """Render a transparent, outlined map of the strongest model influence.

    The outline is an explanation aid, not a lesion segmentation. Keeping most
    of the layer transparent lets clinicians inspect the source photograph.
    """
    from PIL import Image, ImageFilter

    finite(cam, 'Grad-CAM', shape=(None, None), probability=True)
    heat = Image.fromarray(np.uint8(np.asarray(cam) * 255)).resize(size, Image.Resampling.BILINEAR)
    values = np.asarray(heat, dtype=np.float32) / 255
    threshold = max(.55, float(np.quantile(values, .82)))
    hotspot = np.uint8(values >= threshold) * 255
    mask = Image.fromarray(hotspot, mode='L')
    expanded = np.asarray(mask.filter(ImageFilter.MaxFilter(13))) > 0
    contracted = np.asarray(mask.filter(ImageFilter.MinFilter(7))) > 0
    boundary = expanded & ~contracted
    inside = hotspot > 0

    rgba = np.zeros((*values.shape, 4), dtype=np.uint8)
    rgba[expanded] = (255, 205, 55, 34)
    rgba[inside, 0] = 255
    rgba[inside, 1] = 145
    rgba[inside, 2] = 35
    rgba[inside, 3] = np.uint8(42 + values[inside] * 58)
    rgba[boundary] = (255, 232, 86, 245)
    return Image.fromarray(rgba, mode='RGBA')


def explain(model, tensor, target_layer=None):
    import torch
    finite(tensor, 'input', shape=(None, 3, None, None))
    if model.training:
        raise ValueError('Grad-CAM requires model.eval()')
    if not torch.is_grad_enabled():
        raise ValueError('Grad-CAM requires gradients enabled')
    layer = target_layer if target_layer is not None else model.features[-1]
    activations = []
    parameters = list(model.parameters())
    original_requires_grad = [parameter.requires_grad for parameter in parameters]

    # Grad-CAM only needs d(class score)/d(final feature map). Freezing the
    # parameters and detaching at the target layer prevents autograd from
    # retaining the entire EfficientNet-B4 feature graph. This preserves the
    # forward values and target-layer Grad-CAM while substantially reducing the
    # peak RAM required by CPU inference on small service instances.
    for parameter in parameters:
        parameter.requires_grad_(False)

    def capture_target(_module, _inputs, output):
        activation = output.detach().requires_grad_(True)
        activations.append(activation)
        return activation

    handle = layer.register_forward_hook(capture_target)
    try:
        tensor = tensor.detach()
        logits = model(tensor)
        finite(logits, 'logits', shape=(tensor.shape[0], 5))
        if len(activations) != 1:
            raise ValueError('Target layer must run exactly once')
        finite(activations[0], 'activations', shape=(tensor.shape[0], None, None, None))
        grade = int(logits[0].argmax().item())
        gradients = torch.autograd.grad(logits[0, grade], activations[0])[0]
        finite(gradients, 'gradients', shape=tuple(activations[0].shape))
        cam = torch.relu((gradients.mean(dim=(2, 3), keepdim=True) * activations[0]).sum(dim=1))[0]
        cam = cam.detach().cpu().numpy()
        finite(cam, 'Grad-CAM', shape=(None, None))
        span = float(np.ptp(cam))
        if span <= 0:
            raise ValueError('Grad-CAM has no spatial signal; no meaningful heatmap is available')
        return logits.detach(), grade, (cam - cam.min()) / span
    finally:
        handle.remove()
        for parameter, requires_grad in zip(parameters, original_requires_grad):
            parameter.requires_grad_(requires_grad)
