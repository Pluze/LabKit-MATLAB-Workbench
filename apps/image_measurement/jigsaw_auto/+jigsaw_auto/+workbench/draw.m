function draw(axesById,s)
    ax = axesById.canvas;
    labkit.app.plot.clearAxes(ax);
    axis(ax,'off');
    detail=axesById.detail;
    labkit.app.plot.clearAxes(detail);
    axis(detail,'off');
    r = s.result;
    if isempty(r)
        title(ax,"Start with a photo or try the example");
        prompt="Try six tiles to explore the controls";
        if s.photoCount>0
            prompt="Grid → Solve puzzle    ·    Other cuts → Join fragments or strips";
        end
        text(ax,0.5,0.55,prompt,Units="normalized",HorizontalAlignment="center",FontSize=13);
        text(ax,0.5,0.45,"For a complete image, open Create and choose a cut style.",Units="normalized",HorizontalAlignment="center");
        title(detail,"Assemble   →   Check joins   →   Repair and save");
        return
    end
    if s.mode=="Mask"
        image(ax,repmat(double(r.foreground),1,1,3));
        axis(ax,'image','off');
        title(ax,"Detected foreground · first photograph");
        title(detail,"");
        axis(detail,"normal");
        text(detail,.5,.5,"Check for missing or touching pieces. If needed, retake with gaps.", ...
            Units="normalized",HorizontalAlignment="center",FontSize=13);
        return
    end
    pixels=r.image;
    if s.smooth,pixels=s.clean;end
    if s.mode=="Numbers"
        if isfield(r,'stripPath')
            % Mark the full clickable strip even when its number is wider
            % than the strip itself. Neither overlay is part of the export.
            marked = r.labels==s.first | (~s.picking & r.labels==s.second);
            channel = pixels(:,:,3);
            channel(marked) = .35*channel(marked);
            pixels(:,:,3) = channel;
        end
        image(ax,pixels);
        axis(ax,'image','off');
        if isfield(r,'groups')
            id=1:numel(r.groups);
            positions=r.centers;
            if isfield(r,'stripPath')
                % Stagger IDs along the long axis. Hit testing continues
                % to use the strip pixels even when the page is rotated.
                lanes=min(9,ceil(numel(id)/8));
                along=(1+mod(id-1,lanes))/(lanes+1);
                if mod(r.turns,2)==0
                    [~,order]=sort(real(positions));
                    positions(order)=complex(real(positions(order)),1+along*(size(pixels,1)-1));
                else
                    [~,order]=sort(imag(positions));
                    positions(order)=complex(1+along*(size(pixels,2)-1),imag(positions(order)));
                end
            end
        else
            [row,col,id]=find(ceil(r.board/4));
            pitch=size(pixels,1)/size(r.board,1);
            positions=complex(col-.5,row-.5)*pitch;
        end
        for k=1:numel(id)
            color=[1 1 1];
            if id(k)==s.first || (~s.picking && id(k)==s.second)
                color=[1 .85 .1];
            end
            text(ax,real(positions(k)),imag(positions(k)),string(id(k)), ...
                BackgroundColor=color,Color="black",HorizontalAlignment="center");
        end
        if s.picking
            title(ax,"Pick the second piece");
        else
            title(ax,"Pick a pair or enter its IDs");
        end
        axis(detail,"normal");
        title(detail,"");
        if s.picking
            prompt=compose("Piece %d selected · click its neighbor",s.first);
        else
            prompt=compose("Pieces %d + %d · choose Lock and solve",s.first,s.second);
        end
        text(detail,.5,.5,prompt,Units="normalized",HorizontalAlignment="center");
        return
    end
    if s.mode=="Board"
        image(ax,pixels);
        axis(ax,'image','off');
    end
    if isempty(r.cost)
        title(ax,s.note);
        if isfield(r,'groups')
            title(detail,compose("Accepted joins %d · Groups %d",size(r.pairs,1),numel(unique(r.groups))));
        else
            title(detail,"No adjacent pieces to inspect");
        end
        return
    end
    if isfield(r,'groups')
        jigsaw_auto.workbench.drawFragments(ax,detail,s);
        return
    end
    side=size(pixels,1)/size(r.board,1);
    [y,x]=ind2sub(size(r.board),r.joins(s.seam,:));
    center = ([mean(x) mean(y)]-0.5)*side+0.5;
    delta = [diff(y) diff(x)]*side/2;
    if s.mode=="Pieces"
        aligned=cell(1,2);
        for k=1:2
            id=r.pairs(s.seam,k);
            turn=mod(r.board(r.joins(s.seam,k))-1,4);
            piece=labkit.image.im2double(r.tiles{id});
            piece(repmat(~r.masks{id},1,1,3))=.93;
            aligned{k}=rot90(piece,turn);
        end
        if diff(y)==1
            aligned=cellfun(@(tile)rot90(tile),aligned,UniformOutput=false);
        end
        image(ax,cat(2,aligned{:}));
        axis(ax,'image','off');
        title(ax,compose("Pieces %d and %d · compare the facing cuts",r.pairs(s.seam,1),r.pairs(s.seam,2)));
    else
        hold(ax,'on');
        line(ax,center(1)+[-1 1]*delta(1),center(2)+[-1 1]*delta(2),Color="k",LineWidth=5);
        line(ax,center(1)+[-1 1]*delta(1),center(2)+[-1 1]*delta(2),Color=[1 .85 .1],LineWidth=3);
        for k = 1:2
            text(ax,(x(k)-0.5)*side,(y(k)-0.5)*side,string(r.pairs(s.seam,k)), ...
                BackgroundColor="white",Color="black",HorizontalAlignment="center");
        end
        title(ax,"Click a seam to inspect it");
        hold(ax,'off');
    end
    % Sample observed pixels along the edge, away from the overlay.
    source=r.image;
    caption="Left / right";
    if diff(y)==1
        source=permute(source,[2 1 3]);
        center=fliplr(center);
        caption="Top / bottom";
    end
    edge=floor(center(1));
    band=max(1,round(side/8));
    along=round(center(2)-side/2):round(center(2)+side/2)-1;
    strips=permute(source(along,edge-band+1:edge+band,:),[2 1 3]);
    image(detail,strips);
    axis(detail,'image','off');
    if ~isempty(r.matrix)
        ranks=r.ranks(s.seam,:);
        caption=caption+compose(" · edge ranks %d and %d",ranks(1),ranks(2));
    end
    title(detail,caption);

end
