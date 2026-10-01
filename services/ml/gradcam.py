"""Optional predicted-class Grad-CAM, independent of the web application."""
import numpy as np
from safety import finite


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
