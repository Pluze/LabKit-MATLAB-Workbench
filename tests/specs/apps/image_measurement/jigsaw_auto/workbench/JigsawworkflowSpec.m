classdef JigsawworkflowSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:workflow','Env:hidden-gui'})
        function createsAndRepairsTornPuzzle(testCase)
            folder=testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            definition=jigsaw_auto.definition();
            journal=labkittest.temporarySessionJournal(definition,folder);
            runtime=labkittest.createMatlabRuntime(definition,[],struct(),journal);
            cleanup=onCleanup(@()runtime.close());
            [x,y]=meshgrid(linspace(0,1,192),linspace(0,1,128));
            file=fullfile(folder,"art.png");
            imwrite(cat(3,x,y,x.*y),file);
            runtime.applyFileSelection("photos",file,1);
            runtime.applyControlValue("style","Torn");
            runtime.invokeAction("generate");
            r=runtime.State.session.result;
            testCase.verifyTrue(r.score.exact);
            runtime.invokeAction("next");
            runtime.invokeAction("align");
            runtime.invokeAction("numbers");
            runtime.invokeAction("require");
            testCase.verifyEqual(runtime.State.session.result.required,r.pairs(2,:));
            runtime.invokeAction("undo");
            runtime.invokeAction("reject");
            testCase.verifyFalse(ismember(r.pairs(1,:),runtime.State.session.result.pairs,'rows'));
            runtime.invokeAction("undo");
            runtime.invokeAction("rotateBoard");
            testCase.verifyEqual(runtime.State.session.result.labels,rot90(r.labels));
        end

        function reviewsAndRejectsOneJoin(testCase)
            folder = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            definition = jigsaw_auto.definition();
            journal = labkittest.temporarySessionJournal(definition,folder);
            runtime = labkittest.createMatlabRuntime(definition,[],struct(),journal);
            cleanup = onCleanup(@()runtime.close());
            paths = fullfile(folder,["a.png","b.png"]);
            for k = 1:2
                imwrite(ones(8,8)*k/2,paths(k));
            end
            runtime.applyFileSelection("photos",paths,[1 2]);
            toggle = findall(runtime.figureHandle(),"Tag","photos.preview");
            toggle.Value = true;
            toggle.ValueChangedFcn(toggle,[]);
            preview = findall(runtime.figureHandle(),"Tag","photos.thumbnail");
            testCase.verifyNotEmpty(preview.Icon);
            testCase.verifyEqual(runtime.State.session.selection.Indices,[1 2]);
            % Use six isolated pieces in an RGB photo, with position encoded
            % by the horizontal and vertical color gradients.
            pitch=64;
            [x,y]=meshgrid(linspace(0,1,3*pitch),linspace(0,1,2*pitch));
            scene=cat(3,.1+.65*x,.15+.6*y,.1+.1*sin(6*x+4*y));
            photo=ones(300,420,3);
            for k=1:6
                [i,j]=ind2sub([2 3],k);
                photo(30+(i-1)*140+(1:pitch),30+(j-1)*140+(1:pitch),:)= ...
                    scene((i-1)*pitch+(1:pitch),(j-1)*pitch+(1:pitch),:);
            end
            source=fullfile(folder,"board.png");
            imwrite(photo,source);
            runtime.applyFileSelection("photos",source,1);
            runtime.invokeAction("solve");
            testCase.verifyEqual(runtime.State.session.result.board,[1 5 9;13 17 21]);
            runtime.invokeAction("detect");
            testCase.verifyGreaterThan(nnz(runtime.State.session.result.foreground),0);
            runtime.invokeAction("align");
            testCase.verifyEqual(runtime.State.session.mode,"Pieces");
            runtime.invokeAction("assembly");
            runtime.invokeAction("example");
            runtime.invokeAction("next");
            old = runtime.State.session.result.pairs(2,:);
            runtime.invokeAction("reject");
            revised = runtime.State.session.result;
            testCase.verifyFalse(ismember(sort(old),sort(revised.pairs,2),'rows'));
            testCase.verifyTrue(contains(runtime.State.session.note,"Excluded"));
            runtime.invokeAction("undo");
            testCase.verifyEqual(runtime.State.session.result.pairs(2,:),old);
            runtime.invokeAction("numbers");
            testCase.verifyEqual(runtime.State.session.mode,"Numbers");
            runtime.invokeAction("require");
            result=runtime.State.session.result;
            testCase.verifyEqual(result.required,[1 2]);
            runtime.invokeAction("rotateBoard");
            testCase.verifyEqual(runtime.State.session.result.image,rot90(result.image));
            testCase.verifyEqual(runtime.State.session.result.labels,rot90(result.labels));
            runtime.invokeAction("undo");
            testCase.verifyEqual(runtime.State.session.result.board,result.board);
        end
    end
end
