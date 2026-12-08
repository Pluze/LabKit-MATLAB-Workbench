% App-owned runtime definition for labkit_FLIRThermal_app. Expected caller:
% the public app entrypoint. Output is a declarative LabKit app definition;
% side effects are none.
function app = definition()
    app = labkit.app.Definition( ...
        Entrypoint="labkit_FLIRThermal_app", ...
        AppId="flir_thermal", ...
        Title="FLIR Thermal Postprocess", DisplayName="FLIR Thermal", ...
        Family="Image Measurement", AppVersion="1.9.2", Updated="2026-12-07", ...
        Requirements=labkit.contract.requirements( ...
            "image", ">=2.0 <3", ...
            "thermal", ">=1.2 <2"), ...
        CreateState=@createInitialState, RefreshState=@refreshState, ...
        Workbench=flir_thermal.workbench.buildLayout(), PresentWorkbench=@flir_thermal.workbench.present);
end

function state = createInitialState(context, initialInput)
if isempty(initialInput)
    project = flir_thermal.initialData();
else
    project = migratePalette(initialInput);
end
state = struct("project", project, ...
    "session", flir_thermal.createSession(project, context));
end

function state = refreshState(state, context)
state.project = migratePalette(state.project);
state.session = flir_thermal.createSession(state.project, context);
end

function project = migratePalette(project)
if lower(string(project.parameters.palette)) == "parula"
    project.parameters.palette = "viridis";
end
end
