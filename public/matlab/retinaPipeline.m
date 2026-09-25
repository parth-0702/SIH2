function result = retinaPipeline(filename, net)
% SIH26038 research scaffold. Requires Image Processing and Deep Learning Toolboxes.
% net is a trained five-class SeriesNetwork/DAGNetwork. No weights are supplied.
% Class order must be No DR, Mild, Moderate, Severe, Proliferative.
% Candidate masks below are engineering heuristics, NOT validated lesion detection.
I = im2double(imread(filename));
if size(I,3) ~= 3, error('Expected an RGB fundus image.'); end
I = imresize(I,[512 512]);
G = rgb2gray(I); FOV = G > 0.07;
L = imfilter(G,fspecial('laplacian',0.2),'replicate');
if ~any(FOV,'all'), error('Ungradeable image: no visible field.'); end
result.quality.focus = var(L(FOV));
result.quality.illumination = mean(G(FOV));
result.quality.coverage = mean(FOV,'all');
result.quality.thresholdsValidated = false;
if result.quality.focus < 1e-5 || result.quality.coverage < 0.25 || result.quality.illumination < 0.08
    result.status = 'recapture'; result.feedback = 'Refocus, centre the retina and adjust illumination.'; return
end
lab = rgb2lab(I); lum = lab(:,:,1)/100;
lum = imbilatfilt(lum);
background = imgaussfilt(lum,25);
lum = min(max(lum-background+mean(lum(FOV)),0),1);
lab(:,:,1) = 100*adapthisteq(lum,'NumTiles',[8 8],'ClipLimit',0.01);
result.enhanced = min(max(lab2rgb(lab),0),1);
green = result.enhanced(:,:,2);
result.candidates.vessels = (imbothat(green,strel('disk',7)) > 0.05) & FOV;
result.candidates.exudates = bwareaopen((imtophat(green,strel('disk',12)) > 0.10) & FOV,5);
redLesions = (imbothat(green,strel('disk',10)) > 0.08) & FOV & ~result.candidates.vessels;
result.candidates.microaneurysms = bwareafilt(redLesions,[2 20]);
result.candidates.hemorrhages = bwareafilt(redLesions,[21 500]);
blurred = imgaussfilt(G,15); blurred(~FOV) = -Inf;
[~,k] = max(blurred(:)); [y,x] = ind2sub(size(G),k);
result.candidates.opticDiscXY = [x y];
result.candidates.foveaXY = []; % Requires a validated anatomical localization model.
result.candidates.neovascularization = []; % Requires a trained detector, not a vessel threshold.
result.status = 'quality_checked'; result.calibrated = false;
if nargin < 2 || isempty(net)
    result.modelStatus = 'No trained model supplied. Grading and Grad-CAM unavailable.'; return
end
input = imresize(result.enhanced,net.Layers(1).InputSize(1:2));
[label,scores] = classify(net,input);
[~,index] = max(scores); result.grade = index-1;
result.label = string(label); result.probabilities = scores;
result.referable = result.grade >= 2;
result.gradCAM = gradCAM(net,input,label);
result.status = 'awaiting_review';
end
