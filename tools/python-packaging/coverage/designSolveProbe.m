function result = designSolveProbe(mode)
% Shared synthetic inputs for native and compiled scientific regression.
square = polyshape([-2 2 2 -2],[-2 -2 2 2]);
pads = struct("shape",translate(square,[-6 0]),"role","ANODE");
pads(2) = struct("shape",translate(square,[6 0]),"role","CATHODE");
p = struct("conductivity",0.026,"stepMM",2,"drive","Total current", ...
    "current",0.13,"density",0.185,"duration",300,"maxVoltage","", ...
    "gelThicknessMM",1,"gelConcentrationWtPct",2,"collectionMin",2, ...
    "collectionStartMin",0,"gelAfterPulse","Keep on skin");
if mode == "default"
    p.stepMM = 0.5;
    p.collectionMin = 40;
elseif mode == "parallel"
    pads(3) = struct("shape",translate(square,[-6 7]),"role","ANODE");
elseif mode == "limited" || mode == "layer"
    p.maxVoltage = "0.4";
    p.collectionStartMin = 5;
    p.collectionMin = 12;
    p.gelAfterPulse = "Remove";
    if mode == "layer"
        p = rmfield(p,["conductivity","gelThicknessMM","maxVoltage"]);
    end
end
result = iontophoresis_design.analysis.solve(pads,p);
end
