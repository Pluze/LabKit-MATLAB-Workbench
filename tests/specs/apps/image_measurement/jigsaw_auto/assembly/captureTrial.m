function [photo,labels,poses,grid,style] = captureTrial(art,index)
% 3 cut families x 3 surfaces x 3 angles x 4 subjects. Repeat the same
% four source images in order. Use indices 1:108 for diagnostic comparisons.
validateattributes(index,{'double'},{'scalar','integer','>=',1,'<=',108});
styles = ["Grid" "Tabs" "Torn"];
surfaces = ["mat" "wood" "paper"];
angles = [5 19 34];
tilt = angles(1+mod(floor((index-1)/4),3));
surface = surfaces(1+mod(floor((index-1)/12),3));
style = styles(1+floor((index-1)/36));
grid = [2 3];
if style=="Grid"
    grid = [4 4];
end
falloff = [.10 .32 .24 .18];
gloss = [.12 .38 .56 .25];
subject = 1+mod(index-1,4);
[photo,labels,poses] = tabletopPhoto(art,grid,8700+index,tilt,falloff(subject), ...
    gloss(subject),2.04,surface,style);
end
