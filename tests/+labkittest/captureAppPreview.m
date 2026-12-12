function captureAppPreview(fig, appId)
%CAPTUREAPPPREVIEW Optionally export a hidden workflow for documentation.
%   Set LABKIT_PREVIEW_DIR to an existing scratch folder for a manual run.
%   Review the PNG for legibility and local details before publishing.

    folder = string(getenv("LABKIT_PREVIEW_DIR"));
    if folder == ""
        return
    end
    assert(strcmp(fig.Visible, "off"), "Previews require a hidden App.");
    % Keep machine-local fixture paths out of published text fields.
    controls = findall(fig, "Type", "uitextarea", "-or", "Type", "uieditfield");
    restores = cell(numel(controls), 1);
    for k = 1:numel(controls)
        control = controls(k);
        original = control.Value;
        if any(contains(string(original), tempdir))
            restores{k} = onCleanup(@() set(control, "Value", original));
            text = replace(string(original), tempdir, "");
            control.Value = regexprep(text, "tp[0-9a-fA-F_-]{8,}", "sample");
        end
    end
    drawnow;
    exportapp(fig, fullfile(folder, appId + ".png"));
end
