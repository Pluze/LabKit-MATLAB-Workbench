function [stage,advance]=progress(publish)
% Estimate remaining work from monotone solver milestones. Reserve 4% for display.
clock=tic;fraction=0;previous=-1;last=-inf;label="Finding pieces";
stage=@describe;advance=@update;
function describe(message)
 text=lower(string(message));
 if contains(text,"segmen") || contains(text,"foreground"),label="Finding pieces";
 elseif contains(text,"rectify") || contains(text,"geometry") || contains(text,"refitting"),label="Straightening pieces";
 elseif contains(text,"reference"),label="Checking reference";
 elseif contains(text,"preparing"),label="Preparing result";
 else
  label="Matching pieces";
 end
 update(fraction)
end
function update(value)
 fraction=max(fraction,min(1,double(value)));
 elapsed=toc(clock);percent=floor(100*fraction);
 if previous>=0 && percent<100 && (elapsed-last<.18 || (percent==previous && elapsed-last<1)),return,end
 if percent==100
  estimate="Done";
 elseif elapsed<.7 || fraction<.08
  estimate="Estimating time";
 else
  seconds=max(1,round(elapsed*(1-fraction)/fraction));
  estimate=sprintf("About %d s left",seconds);
 end
 publish(sprintf("%s | %d%% | %s",label,percent,estimate));
 previous=percent;last=elapsed;
end
end
