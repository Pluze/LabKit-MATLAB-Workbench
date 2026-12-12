function captureLauncherPreview()
%CAPTURELAUNCHERPREVIEW Export the public App catalog from a clean checkout.
    root = labkittest.setup();
    assert(getenv("LABKIT_GUI_TEST_MODE") == "hidden");
    setappdata(groot, "labkitLauncherGuiTestMode", "hidden");
    cleanup = onCleanup(@() rmappdata(groot, "labkitLauncherGuiTestMode"));
    fig = labkit.app.internal.launcher.createLauncher(root);
    closeFigure = onCleanup(@() delete(fig));
    view = getappdata(fig, "labkitLauncherView");
    view.scope.Value = "Public";
    view.scope.ValueChangedFcn(view.scope, []);
    view.status.Value = regexprep(string(view.status.Value), "^\d+:\d+:\d+\s+›\s+", "");
    labkittest.captureAppPreview(fig, "launcher");
end
