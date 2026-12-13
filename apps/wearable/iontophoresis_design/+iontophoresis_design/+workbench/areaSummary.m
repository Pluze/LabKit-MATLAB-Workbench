function view=areaSummary(applicationState)
% Convert input area from mm² to cm² and mA s to mC.
p=applicationState.project;
area=p.areaMM2/100;
charge=p.current*p.duration;
volume=p.areaMM2*p.gelThicknessMM;
% Aqueous gel density of 1 mg/uL, consistent with transportSweat.
mass=volume*p.gelConcentrationWtPct/100;
drive=compose("Mean current density %.4g mA/cm²",p.current/area)+newline+ ...
    compose("Charge %.4g mC",charge)+newline+ ...
    compose("Gel volume %.4g µL",volume)+newline+ ...
    compose("Initial carbachol chloride %.4g mg",mass);
inletArea=pi*(p.diameter/2)^2;
inlet=compose("Opening area %.4g mm²",inletArea)+newline+ ...
    "Opening area alone cannot determine sweat flow.";
view=labkit.app.view.Snapshot().text("drive",drive).text("inlet",inlet);
end
