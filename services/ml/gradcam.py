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
    handle = layer.register_forward_hook(lambda _m, _i, output: activations.append(output))
    try:
        tensor = tensor.detach().requires_grad_(True)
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
