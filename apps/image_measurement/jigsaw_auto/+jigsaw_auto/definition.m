function app=definition()
% Declare one product contract for the launcher and the workbench.
app=labkit.app.Definition(Entrypoint="labkit_JigsawAuto_app",AppId="jigsaw_auto", ...
    Title="Jigsaw Auto",DisplayName="Jigsaw Auto",Family="Image Measurement", ...
    AppVersion="1.0.0",Updated="2026-12-18", ...
    Requirements=labkit.contract.requirements("app",">=3.11 <4","image",">=2.0 <3"), ...
    CreateState=@create,RefreshState=@refresh, ...
    Workbench=jigsaw_auto.workbench.buildLayout(), ...
    PresentWorkbench=@jigsaw_auto.workbench.present);
end

function applicationState=create(~,initialInput)
if isempty(initialInput)
    initialInput=jigsaw_auto.initialData();
end
applicationState=struct('project',initialInput,'session',jigsaw_auto.createSession(initialInput));
end

function applicationState=refresh(applicationState,~)
applicationState.session=jigsaw_auto.createSession(applicationState.project);
end
