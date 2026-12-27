classdef JigsawTableForegroundSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function bridgesInkAcrossAFullLengthStripOnly(testCase)
            page = false(240,220);
            for col=[20 52 84 116 148 180]
                page(25:215,col+(1:11)) = true;
            end
            broken = page;
            broken(70:73,53:63) = false;
            rgb = uint8(repmat(43+179*broken,1,1,3));
            restored = jigsaw_auto.sourceFiles.lightingMask(rgb,broken);
            testCase.verifyEqual(restored,page);
            % The same four-pixel gap must not join parallel full strips.
            separate = page;
            separate(25:215,36:46) = true;
            rgb = uint8(repmat(43+179*separate,1,1,3));
            testCase.verifyEqual(jigsaw_auto.sourceFiles.lightingMask(rgb,separate),separate);
        end

        function recoversNeutralFacesOnDarkCloth(testCase)
            [x,y] = meshgrid(1:200,1:160);
            truth = abs(mod(x,40)-20)<10 & abs(mod(y,40)-20)<10;
            rgb = uint8(repmat(60+38*truth,1,1,3));
            initial = truth & (x<120 | y<70 | mod(x,40)==20);
            initial(10:110,17:19) = true;
            mask = jigsaw_auto.sourceFiles.lightingMask(rgb,initial);
            testCase.verifyEqual(mask,truth);
            testCase.verifyEqual(jigsaw_auto.sourceFiles.lightingMask(rgb,mask),mask);
        end

        function separatesFacesLinkedByFalseShadowBridges(testCase)
            [x,y] = meshgrid(1:360,1:270);
            desk = 218+.1*x-.19*y+7*cos(y/11);
            rgb = repmat(desk,1,1,3);
            truth = false(size(x));
            initial = truth;
            for row=1:6
                rows = 42*row+(-12:12);
                initial(42*row+(-1:1),29:331) = true;
                for col=1:8
                    truth(rows,40*col+(-11:11)) = true;
                end
            end
            rgb(:,:,1) = desk-70*truth;
            rgb(:,:,2) = desk-15*truth;
            % The first mask joined each row. The color change from the
            % paper to the table is visible even across the bright region.
            mask = jigsaw_auto.sourceFiles.lightingMask(uint8(rgb),initial | truth);
            testCase.verifyEqual(mask,truth);
            testCase.verifyEqual(jigsaw_auto.sourceFiles.lightingMask(uint8(rgb),mask),mask);
        end

        function recoversWeakChromaWithoutIncludingTheTable(testCase)
            image=repmat(uint8(140),160,160,3);
            image(41:120,41:120,1)=143;
            coarse=jigsaw_auto.sourceFiles.tableMask(image,1);
            fine=jigsaw_auto.sourceFiles.tableMask(image,3);
            testCase.verifyFalse(coarse(80,80));
            testCase.verifyTrue(fine(80,80));
            testCase.verifyFalse(any(fine(1:20,:),'all'));
            testCase.verifyEqual(jigsaw_auto.sourceFiles.tableMask(image,3),fine);
        end

        function separatesDarkShardsFromIlluminationBands(testCase)
            % Eighty independently drawn polygons supply the foreground
            % oracle. Broad illumination bands should not become scraps.
            [x,y]=meshgrid(1:960,1:640);
            background=59+17*sin(y/19+1.7*sin(x/160))+11*cos(x/110)+.035*x-.022*y;
            stream=RandStream('mt19937ar','Seed',528);
            rgb=repmat(background,1,1,3)+2*randn(stream,640,960,3);
            truth=false(640,960);
            for k=1:80
                [column,row]=ind2sub([10 8],k);
                center=[55+93*(column-1) 38+80*(row-1)];
                angle=(0:4)*2*pi/5+.14*k;
                radius=12+4*sin(k+(1:5));
                body=inpolygon(x,y,center(1)+radius.*cos(angle),center(2)+radius.*sin(angle));
                truth=truth | body;
                color=[6+mod(k,4)*5 8+mod(k,3)*5 11];
                if mod(k,3)==0
                    color=[152 23 26];
                end
                for c=1:3
                    plane=rgb(:,:,c);
                    plane(body)=color(c)+.12*(x(body)-center(1));
                    rgb(:,:,c)=plane;
                end
            end
            for c=1:3
                rgb(:,:,c)=jigsaw_auto.pixels.gaussian(rgb(:,:,c),1.05);
            end
            mask=jigsaw_auto.sourceFiles.fragmentMask(uint8(rgb));
            components=jigsaw_auto.pixels.components(mask);
            testCase.verifyLessThanOrEqual(abs(components.NumObjects-80),6);
            overlap=nnz(mask & truth)/nnz(mask | truth);
            testCase.verifyGreaterThan(overlap,.65);
        end

        function verifiesTableForeground(testCase)
            a=repmat(uint8(140),160,160,3);
            a(41:120,41:120,1)=240;
            mask=jigsaw_auto.sourceFiles.tableMask(a);
            testCase.verifyTrue(mask(80,80));
            testCase.verifyFalse(mask(10,10));
        end
    end
end
