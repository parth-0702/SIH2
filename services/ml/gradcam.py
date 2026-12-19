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
    """Render a transparent, three-level map of predicted-class influence.

    Cyan, amber and magenta contours show supporting, high and highest relative
    influence respectively. The contours are an explanation aid, not lesion
    segmentation. Keeping the layer mostly transparent lets clinicians inspect
    the source photograph and judge whether attention is clinically plausible.
    """
    from PIL import Image, ImageFilter

    finite(cam, 'Grad-CAM', shape=(None, None), probability=True)
    heat = Image.fromarray(np.uint8(np.asarray(cam) * 255)).resize(size, Image.Resampling.BILINEAR)
    values = np.asarray(heat, dtype=np.float32) / 255
    field = np.ones(values.shape, dtype=bool) if source_image is None else retinal_field_mask(source_image, size)
    rgba = np.zeros((*values.shape, 4), dtype=np.uint8)

    # Absolute floors stop a mostly-zero CAM from turning the entire retina
    # into a hotspot; quantiles adapt the tiers to each normalized explanation.
    tiers = (
        (max(.45, float(np.quantile(values, .74))), (53, 212, 255), 18, 205),
        (max(.65, float(np.quantile(values, .86))), (255, 194, 51), 28, 235),
        (max(.82, float(np.quantile(values, .94))), (255, 55, 95), 42, 255),
    )
    for threshold, colour, fill_alpha, boundary_alpha in tiers:
        inside = (values >= threshold) & field
        mask = Image.fromarray(np.uint8(inside) * 255, mode='L')
        expanded = (np.asarray(mask.filter(ImageFilter.MaxFilter(11))) > 0) & field
        contracted = (np.asarray(mask.filter(ImageFilter.MinFilter(5))) > 0) & field
        boundary = expanded & ~contracted
        rgba[expanded, :3] = colour
        rgba[expanded, 3] = fill_alpha
        rgba[boundary, :3] = colour
        rgba[boundary, 3] = boundary_alpha

    rgba[~field] = 0
    return Image.fromarray(rgba, mode='RGBA')


def explain_visible(model, tensor, image):
    """Retry a genuine earlier feature block if masking hides the final map."""
    reference = None
    for index in (-1, -2, -3):
        try:
            logits, grade, cam = explain(model, tensor, model.features[index])
        except NoSpatialSignal:
            continue
        if reference is not None and grade != reference:
            raise ValueError("Inconsistent grade between explanation layers")
        reference = grade
        overlay = render_attention_overlay(cam, source_image=image)
        if np.count_nonzero(np.asarray(overlay)[:, :, 3] >= 128) >= 16:
            return logits, grade, overlay, index
    raise NoSpatialSignal("No visible retinal Grad-CAM signal. Independent review required.")


class NoSpatialSignal(ValueError):
    pass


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
            raise NoSpatialSignal('Grad-CAM has no spatial signal; no meaningful heatmap is available')
        return logits.detach(), grade, (cam - cam.min()) / span
    finally:
        handle.remove()
        for parameter, requires_grad in zip(parameters, original_requires_grad):
            parameter.requires_grad_(requires_grad)
