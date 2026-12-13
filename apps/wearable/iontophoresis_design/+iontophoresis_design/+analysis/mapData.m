function [data,heading,unit] = mapData(r,map,index,frame,scenario)
    switch map
        case "Electric field"
            data = r.field(:,:,index);
            heading = compose("%s · |E| at %.3g mm",r.layers(index),r.sliceDepth(index));
            unit = "V/m";
        case "Tissue current density"
            data = r.sigma(index)*r.field(:,:,index);
            heading = compose("%s · |J| at %.3g mm",r.layers(index),r.sliceDepth(index));
            unit = "A/m²";
        case "Carbachol concentration"
            data=double(r.sweat.frames(:,:,index,frame,scenario));
            heading=compose("Carbachol at %.3g mm · %.3g min",r.sliceDepth(index),r.sweat.frameMin(frame));
            unit="mmol/L fluid";
        case "Field at 5 mm"
            data=reshape(interp1(r.sliceDepth,reshape(r.field,[],numel(r.sliceDepth)).',5),size(r.field,1),size(r.field,2));
            heading="Electric field at 5 mm · Kim Fig. S8";
            unit="V/m";
        case "Potential"
            data = r.potential(:,:,index);
            heading = compose("%s · potential at %.3g mm",r.layers(index),r.sliceDepth(index));
            unit = "V";
        case "Contact current"
            data = r.normal/10;
            heading = "Inward contact current density";
            unit = "mA/cm²";
        case "Anodal charge"
            data = r.charge;
            heading = "Cumulative anodal charge density";
            unit = "C/m²";
        case "Anodal exposure"
            positive = max(r.normal,0);
            peak=max(positive,[],"all");
            data=positive;
            if peak>0
                data=data/peak;
            end
            heading = "Relative anodal electrical exposure";
            unit = "Relative to peak (unitless)";
    end
end
