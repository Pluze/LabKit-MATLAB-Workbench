classdef RamanSourceSpec < matlab.unittest.TestCase
    methods (Test, TestTags = {'Contract:source', 'Env:headless'})
        function delimited(testCase)
            folder = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            file = fullfile(folder,"pair.csv");
            x = (6:-1:1)';
            writetable(table(x,x*2,x*3,VariableNames=["Shift","First","Next"]),file);
            t = raman.sourceFiles.readSpectra(file);
            testCase.verifyEqual([t.name],["First","Next"]);
            testCase.verifyEqual(t(2).y,flipud(x)*3);
            for ext = [".txt",".tsv",".dat",".xlsx"]
                path = fullfile(folder,"trace"+ext);
                if ext==".xlsx"
                    writematrix([x x],path);
                else
                    writematrix([x x],path,FileType="text",Delimiter="tab");
                end
                singleTrace = raman.sourceFiles.readSpectra(path);
                testCase.verifyEqual(singleTrace.y,flipud(x));
            end
            writematrix([x x],file);
            t = raman.sourceFiles.readSpectra(file);
            testCase.verifyEqual(t.x,flipud(x));
            writematrix([[8; x(2:end)] x],file);
            testCase.verifyError(@()raman.sourceFiles.readSpectra(file),"raman:Spacing");
        end

        function nativeGroup(testCase)
            folder = testCase.applyFixture(matlab.unittest.fixtures.TemporaryFolderFixture).Folder;
            file = fullfile(folder,"series.spg");
            fixture(file,32);
            t = raman.sourceFiles.readSpectra(file);
            testCase.verifyEqual([t.name],["A","B"]);
            testCase.verifyEqual(t(2).y,(2:6)');
            fixture(file,1);
            testCase.verifyError(@()raman.sourceFiles.readSpectra(file),"raman:Units");
        end
    end
end

function fixture(file,units)
fid = fopen(file,"w","ieee-le");
cleanup = onCleanup(@()fclose(fid));
fwrite(fid,zeros(1200,1),"uint8");
fseek(fid,0,"bof");
fwrite(fid,'Spectral Data File',"uint8");
fseek(fid,294,"bof");
fwrite(fid,6,"uint16");
for i = 1:2
    start = 410+320*(i-1);
    fseek(fid,304+48*(i-1),"bof");
    for block = [2 start 24;107 start+24 256;3 start+280 20]'
        fwrite(fid,block(1),"uint16");
        fwrite(fid,block(2:3),"uint32");
        fwrite(fid,zeros(6,1),"uint8");
    end
    fseek(fid,start+4,"bof");
    fwrite(fid,[5 units 31],"uint32");
    fwrite(fid,[1 5],"single");
    fwrite(fid,64+i,"uint8");
    fseek(fid,start+280,"bof");
    fwrite(fid,i:i+4,"single");
end
end
