function applicationState = changePalette( ...
        applicationState, palette, callbackContext)
%CHANGEPALETTE Normalize the thermal display palette.
palette = lower(string(palette));
if any(palette == flir_thermal.displayMapping.paletteChoices())
    applicationState.project.parameters.palette = palette;
    applicationState = invalidateResults(applicationState);
    callbackContext.log("info", ...
        "flir_thermal.displaymapping.changepalette.status", ...
        "Thermal palette: " + palette + ".");
end
end

function applicationState = invalidateResults(applicationState)

applicationState.project.results.resultManifestPath = "";
end
