function verifyIndependentAppNative(appRoot, expectedImpulseNs, expectedTimeSeconds, options)
% Verify the external Force Impulse fixture via the hidden native Launcher path.
arguments
    appRoot (1,1) string
    expectedImpulseNs (1,1) double
    expectedTimeSeconds (1,3) double
    options.InitialGain (1,1) double = 1
    options.PeakN (1,1) double = 6
    options.CheckPeakColumn (1,1) logical = false
end

assert(strcmpi(getenv("LABKIT_GUI_TEST_MODE"), "hidden"), ...
    "Run the native Force Impulse probe in hidden GUI mode.");
assert(strcmp(get(groot, "DefaultFigureVisible"), "off"), ...
    "Disable default figure visibility before running the probe.");
addpath(appRoot);
pathCleanup = onCleanup(@() rmpath(appRoot));
fig = labkit_ForceImpulse_app();
figureCleanup = onCleanup(@() delete(fig));
assert(fig.Visible == "off");

gain = findobj(fig, Tag="gain");
button = findobj(fig, Tag="integrate");
result = findobj(fig, Tag="result");
assert(isscalar(gain) && isscalar(button) && isscalar(result));
assert(isempty(result.Data));
assert(gain.Value == options.InitialGain);

gain.Value = 3;
gain.ValueChangedFcn(gain, []);
button.ButtonPushedFcn(button, []);
drawnow;

expectedData = expectedImpulseNs;
if options.CheckPeakColumn
    expectedData(2) = options.PeakN;
    assert(isequal(string(result.ColumnName(:)), ["Impulse (N s)"; "Peak (N)"]));
end
assert(isequal(result.Data, num2cell(expectedData)) || isequal(result.Data, expectedData));
lines = findobj(fig, Type="line");
assert(isscalar(lines));
assert(isequal(lines.XData, expectedTimeSeconds));
assert(isequal(lines.YData, [0 options.PeakN 0]));
assert(fig.Visible == "off");
delete(figureCleanup);
delete(pathCleanup);
fprintf("PASS native Force Impulse: %.6g N s, plotted calibrated samples\n", expectedImpulseNs);
end
