function score=grade(board,truth)
% Compare complete poses in a single global frame, including rectangular swaps.
score=struct('correct',-1,'positions',0,'turns',0);
for turns=0:3
    aligned=jigsaw_auto.assembly.turnBoard(board,turns);
    if ~isequal(size(aligned),size(truth)),continue,end
    correct=nnz(aligned==truth);
    positions=nnz(ceil(aligned/4)==ceil(truth/4));
    if correct>score.correct || (correct==score.correct && positions>score.positions)
        score.correct=correct;
        score.positions=positions;
        score.turns=turns;
    end
end
score.exact=score.correct==numel(truth);
score.summary=compose("%d/%d poses · %d positions correct",score.correct,numel(truth),score.positions);
end
