function [support,spin,coverage] = frameSupport(boundary,areaCovered)
% Reward only the last fifth of frame coverage, saturating at one vote.
best = inf;
% A rectangle repeats every quarter turn. One-degree samples bound
% quantization to half a degree without choosing a subject orientation.
for degrees=-45:44
    unit = exp(1i*degrees*pi/180);
    z = boundary*unit;
    area = (max(real(z))-min(real(z))+1)*(max(imag(z))-min(imag(z))+1);
    if area<best
        best = area;
        spin = unit;
    end
end
coverage = areaCovered/best;
support = max(0,min(1,(coverage-.8)/.2));
end
