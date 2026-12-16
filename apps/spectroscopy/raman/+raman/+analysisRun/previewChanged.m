function applicationState = previewChanged(applicationState,~,~)
% Only the focused trace is varied. Never read files or change the saved run.
s = applicationState.session;
if isempty(s.result)
    return
end
index = 1;
if s.focus~="All spectra"
    index = find([s.result.name]==s.focus,1);
end
t = s.result(index);
p = s.settings;
n = numel(t.x);
span = (p.high-p.low)/4;
if span>=1
    span = round(span);
end
switch s.parameter
    case "Stiffness"
        key = "lambda";
        pair = [p.lambda/10,min(1e10,p.lambda*10)];
        if p.lambda==0
            pair = [1e5 1e7];
        elseif p.lambda==1e10
            pair = [1e8 1e9];
        end
        hint = "Published λ range 10²–10⁹. Higher stiffness follows less curvature. Zero bypasses correction.";
    case "Asymmetry"
        key = "asymmetry";
        pair = [0.001 0.1];
        hint = "Published p range 0.001–0.1. Larger values can pull the baseline into peaks.";
    case "Window"
        key = "window";
        largest = min(101,n-mod(n+1,2));
        pair = [0 min(31,largest)];
        if p.window==pair(2)
            pair(2) = min(11,largest);
        elseif p.window==0
            pair(1) = min(11,largest);
        end
        hint = "Odd 5–"+largest+" or 0 for off. Studies used 11 or 21. Longer windows flatten narrow peaks.";
    case "Prominence"
        key = "noiseFactor";
        pair = [3 5];
        hint = "Try 3–5 × noise. Increasing the threshold removes weak candidates without changing the curve.";
    case "Min width"
        key = "minWidth";
        pair = [5 9];
        hint = "Try 5–9 samples near 0.5 cm⁻¹ per step. Larger widths reject sharp peaks and spikes.";
    case "Lower limit"
        key = "low";
        pair = [max(t.x(1),p.low-span) p.low+span];
        hint = "Lower edge in cm⁻¹. Raise it to exclude lower shifts. Watch the band maximum and area.";
    case "Upper limit"
        key = "high";
        pair = [p.high-span min(t.x(end),p.high+span)];
        hint = "Upper edge in cm⁻¹. Lower it to exclude higher shifts. Watch the band maximum and area.";
end
if isempty(s.preview) || s.preview.key~=key || s.preview.index~=index
    s.trialA = pair(1);
    s.trialB = pair(2);
end
values = [p.(key) s.trialA s.trialB];
preview = struct("key",key,"index",index,"values",values,"items",[], ...
    "note",t.name+"  ·  "+hint);
invalid = "";
v = values(2:3);
switch key
    case "lambda"
        if any(v<0 | v>1e10), invalid = "Use stiffness from 0 to 1e10."; end
    case "asymmetry"
        if any(v<0.0001 | v>0.4999), invalid = "Use p from 0.0001 to 0.4999."; end
    case "window"
        if any(v~=0 & (v<5 | v>largest | mod(v,2)~=1))
            invalid = "Use zero or an odd window from 5 to "+largest+".";
        end
    case "noiseFactor"
        if any(v<0 | v>1e4), invalid = "Use noise factors from 0 to 10000."; end
    case "minWidth"
        if any(v<1 | v>1e6 | v~=fix(v)), invalid = "Use integer sample widths from 1 to 1000000."; end
    case {"low","high"}
        if t.x(1)>p.low || t.x(end)<p.high || any(v<t.x(1) | v>t.x(end)) || ...
                (key=="low" && any(v>=p.high)) || (key=="high" && any(v<=p.low))
            invalid = "Choose increasing limits inside the measured spectrum for the run and both trials.";
        end
end
if any(~isfinite(v))
    invalid = "Enter finite trial values.";
end
if invalid==""
    items = {t,[],[]};
    for k = 2:3
        p.(key) = double(values(k));
        items{k} = raman.analysisRun.analyze(t,p);
    end
    items = [items{:}];
    preview.items = items;
    if ismember(key,["low","high"]) && any(arrayfun(@(a) isnan(a.band(1)),items))
        preview.note = "Each band must include at least two measured points.";
        preview.items = [];
    end
else
    preview.note = invalid;
end
s.preview = preview;
applicationState.session = s;
end
