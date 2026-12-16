function applicationState = runSelected(applicationState,callbackContext)
project = applicationState.project;
session = applicationState.session;
indices = session.files.Indices;
paths = labkit.app.source.paths(project.sources);
groups = cell(1,numel(indices));
for i = 1:numel(indices)
    path = paths(indices(i));
    group = raman.sourceFiles.readSpectra(path);
    [~,stem] = fileparts(string(path));
    for j = 1:numel(group)
        group(j).source = stem;
        group(j).name = indices(i)+"."+j+"  "+group(j).name;
    end
    groups{i} = group;
end
result = raman.analysisRun.analyze([groups{:}],project.settings);
session.result = result;
session.settings = project.settings;
session.indices = indices;
session.paths = paths;
session.revision = session.revision+1;
session.focus = "All spectra";
session.reference = "None";
session.preview = [];
applicationState.session = session;
applicationState = raman.analysisRun.previewChanged(applicationState,[],callbackContext);
callbackContext.log("info","raman.analysis.completed","Raman analysis complete.");
end
