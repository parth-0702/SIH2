function model = buildWorkflow(scenarioFile)
% Generates a real Simulink capacity model from the web demo's scenario JSON.
% Run buildWorkflow or buildWorkflow('workflow-scenario.json').
% MATLAB + Simulink required. Model units: hours; capacities: images per day.
s = struct('centres',24,'arrivals',40,'bandwidth',2,'imageMB',3, ...
 'processing',4.2,'workers',1,'doctors',4,'reviewSeconds',30,'hours',8,'days',250);
if nargin > 0
    imported = jsondecode(fileread(scenarioFile)); s = imported.scenario;
end
names = fieldnames(s);
for k = 1:numel(names)
    validateattributes(s.(names{k}),{'numeric'},{'scalar','finite','positive'});
end
capacity = [s.centres*s.arrivals, floor(s.bandwidth*1e6*s.hours*3600/(s.imageMB*8e6)), ...
 floor(s.workers*s.hours*3600/s.processing), floor(s.doctors*s.hours*3600/s.reviewSeconds)];
model = ['RetinaWorkflow_' char(datetime('now','Format','yyyyMMdd_HHmmss_SSS'))];
new_system(model); open_system(model);
labels = {'Acquisition','Bandwidth','Processing','Review'};
for i=1:4
    add_block('simulink/Sources/Constant',[model '/' labels{i}], ...
     'Value',num2str(capacity(i)),'Position',[30 30+80*i 150 65+80*i]);
end
add_block('simulink/Math Operations/MinMax',[model '/DailyThroughput'], ...
 'Function','min','Inputs','4','Position',[230 170 285 290]);
for i=1:4, add_line(model,[labels{i} '/1'],['DailyThroughput/' num2str(i)],'autorouting','on'); end
add_block('simulink/Math Operations/Gain',[model '/PerHour'],'Gain',num2str(1/s.hours),'Position',[340 200 410 240]);
add_block('simulink/Continuous/Integrator',[model '/CumulativeReviews'],'Position',[465 200 505 240]);
add_block('simulink/Sinks/To Workspace',[model '/Reviews'],'VariableName','reviews','SaveFormat','Timeseries','Position',[570 200 680 240]);
add_line(model,'DailyThroughput/1','PerHour/1'); add_line(model,'PerHour/1','CumulativeReviews/1'); add_line(model,'CumulativeReviews/1','Reviews/1');
add_block('simulink/Sources/Constant',[model '/BacklogPerHour'],'Value',num2str((capacity(1)-min(capacity))/s.hours),'Position',[340 340 430 380]);
add_block('simulink/Continuous/Integrator',[model '/CumulativeBacklog'],'Position',[465 340 505 380]);
add_block('simulink/Sinks/To Workspace',[model '/Backlog'],'VariableName','backlog','SaveFormat','Timeseries','Position',[570 340 680 380]);
add_line(model,'BacklogPerHour/1','CumulativeBacklog/1'); add_line(model,'CumulativeBacklog/1','Backlog/1');
set_param(model,'StopTime',num2str(s.hours),'Solver','ode45','MaxStep','0.1');
save_system(model); sim(model);
daily = min(capacity);
[~, bottleneck] = min(capacity);
utilization = daily ./ capacity;
transmissionSeconds = s.imageMB * 8 / s.bandwidth;
fprintf('Completed/day: %g; annual capacity: %g; backlog/day: %g\n',daily,daily*s.days,capacity(1)-daily);
fprintf('images/day demand: %g\n', capacity(1));
fprintf('acquisition/day: %g\n', capacity(1));
fprintf('bandwidth images/day: %g\n', capacity(2));
fprintf('inference images/day: %g\n', capacity(3));
fprintf('reviewer images/day: %g\n', capacity(4));
fprintf('transmission seconds/image: %g\n', transmissionSeconds);
fprintf('bottleneck: %s\n', labels{bottleneck});
fprintf('utilization acquisition, bandwidth, processing, review: %g %g %g %g\n', utilization);
% Equations match src/demo/domain.ts simulate(). Runtime needs MATLAB + Simulink.
% This deterministic fluid model is a scaffold, not a validated field simulation.
end
