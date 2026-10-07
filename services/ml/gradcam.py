"""Optional predicted-class Grad-CAM, independent of the web application."""
import numpy as np
from safety import finite


def _largest_component(mask):
    """Return only the largest 8-connected component of a small boolean mask."""
    mask = np.asarray(mask, dtype=bool)
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    largest = []
    for start_y, start_x in zip(*np.nonzero(mask & ~seen)):
        if seen[start_y, start_x]:
            continue
        stack = [(int(start_y), int(start_x))]
        seen[start_y, start_x] = True
        component = []
        while stack:
            y, x = stack.pop()
            component.append((y, x))
            for ny in range(max(0, y - 1), min(height, y + 2)):
                for nx in range(max(0, x - 1), min(width, x + 2)):
                    if mask[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        if len(component) > len(largest):
            largest = component
    result = np.zeros_like(mask, dtype=bool)
    if largest:
        ys, xs = zip(*largest)
        result[np.asarray(ys), np.asarray(xs)] = True
    return result


def retinal_field_mask(source_image, size=(380, 380)):
    """Detect the visible retinal field while excluding black camera borders.

    This is a display-safety mask, not a clinical retinal segmentation.  It is
    deliberately derived from the same RGB pixels and target geometry used by
    the classifier so the attention overlay cannot drift relative to the image.
    """
    from PIL import Image, ImageFilter

    source = source_image.convert('RGB').resize(size, Image.Resampling.BILINEAR)
    rgb = np.asarray(source, dtype=np.uint8)
    gray = np.asarray(source.convert('L'), dtype=np.uint8)
    maximum = rgb.max(axis=2)
    minimum = rgb.min(axis=2)

    # Black borders have almost no intensity or colour.  The colour clause
    # retains genuinely dark fundus fields without admitting isolated UI-like
    # bright marks in the border; the largest-component step removes those.
    candidate = (gray >= 12) | ((maximum >= 18) & ((maximum - minimum) >= 4))
    working = Image.fromarray(np.uint8(candidate) * 255, mode='L')
    kernel = max(3, (min(size) // 60) | 1)
    working = working.filter(ImageFilter.MaxFilter(kernel)).filter(ImageFilter.MinFilter(kernel))
    field = _largest_component(np.asarray(working) > 0)

    # A full-frame acquisition is valid. An implausibly tiny component is not;
    # fail closed so no attention is drawn in an uncertain field.
    if field.mean() < .05:
        return np.zeros((size[1], size[0]), dtype=bool)
    return field


def render_attention_overlay(cam, size=(380, 380), source_image=None):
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
    field = np.ones(values.shape, dtype=bool) if source_image is None else retinal_field_mask(source_image, size)
    inside = (hotspot > 0) & field
    mask = Image.fromarray(np.uint8(inside) * 255, mode='L')
    expanded = (np.asarray(mask.filter(ImageFilter.MaxFilter(13))) > 0) & field
    contracted = (np.asarray(mask.filter(ImageFilter.MinFilter(7))) > 0) & field
    boundary = expanded & ~contracted

    rgba = np.zeros((*values.shape, 4), dtype=np.uint8)
    rgba[expanded] = (255, 205, 55, 34)
    rgba[inside, 0] = 255
    rgba[inside, 1] = 145
    rgba[inside, 2] = 35
    rgba[inside, 3] = np.uint8(42 + values[inside] * 58)
    rgba[boundary] = (255, 232, 86, 245)
    rgba[~field] = 0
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
