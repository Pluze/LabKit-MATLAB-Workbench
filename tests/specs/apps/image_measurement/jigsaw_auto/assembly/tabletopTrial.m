function [photo,labels,poses] = tabletopTrial(art,index)
% Reproduce a 36-photo panel with four artworks, three tilt angles and
% three substrates. Pass artwork 1+mod(index-1,4) to compare like subjects.
validateattributes(index,{'double'},{'scalar','integer','>=',1,'<=',36});
surfaces = ["paper" "mat" "wood"];
tilts = [6 23 38];
falloff = [.12 .25 .38];
gloss = [.05 .38 .72];
subject = 1+mod(index-1,4);
angle = 1+mod(floor((index-1)/4),3);
surface = 1+floor((index-1)/12);
[photo,labels,poses] = tabletopPhoto(art,[4 4],1100+index,tilts(angle), ...
    falloff(1+mod(subject+angle,3)),gloss(1+mod(subject+surface,3)), ...
    1.84,surfaces(surface));
end
