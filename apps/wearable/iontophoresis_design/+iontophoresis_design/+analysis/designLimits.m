function limits = designLimits()
% Literature-bracketed design sweeps. Endpoints are from different studies.
limits = struct("current",[0.25 2],"density",[0.185 0.5],"duration",[10 600], ...
    "conductivity",0.1,"meshes",["32","64","96","128","192"]);
end
