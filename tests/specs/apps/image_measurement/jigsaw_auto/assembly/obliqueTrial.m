function [photo,truth] = obliqueTrial(art,index)
% Use six independent source pictures in repeating order. Store the
% answer separately and encode the returned pixels at truth.quality.
validateattributes(index,{'double'},{'scalar','integer','>=',1,'<=',36});
trial = index-1;
group = floor(trial/6);
subject = mod(trial,6);
angles = [-14 23 31 -32 8 -21];
surfaces = ["wood" "mat" "paper"];
styles = ["Tabs" "Torn"];
truth.angle = angles(1+mod(group+subject,6));
truth.turn = mod(group+floor(subject/2),2);
truth.seed = 80300+trial;
truth.quality = 84+mod(5*trial,13);
truth.focal = 1410+mod(trial*73,185);
truth.surface = surfaces(1+mod(group+2*subject,3));
truth.style = styles(1+mod(group+trial,2));
truth.gloss = .15+.12*mod(trial,4);
truth.falloff = .17+.07*mod(trial,3);
[photo,labels,camera] = tabletopPhoto(art,[2 3],truth.seed,truth.angle, ...
    truth.falloff,truth.gloss,2.04,truth.surface,truth.style,truth.focal);
% Pose columns are ID, column, row and the inverse in-plane rotation.
% rot90 maps a local image vector z to -i*z, so its inverse needs +pi/2.
truth.poses = camera;
if truth.turn
    truth.poses(:,2:4) = [camera(:,3) size(photo,2)+1-camera(:,2) camera(:,4)+pi/2];
end
photo = rot90(photo,truth.turn);
truth.labels = rot90(labels,truth.turn);
[~,~,~,truth.owner] = jigsaw_auto.assembly.cutArtwork(art,[2 3],truth.seed+401,truth.style);
end
