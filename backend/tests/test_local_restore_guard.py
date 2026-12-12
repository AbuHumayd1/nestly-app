import pytest
from scripts.verify_local_restore import local_url,compare,private_output

@pytest.mark.parametrize('value',['postgresql://u@remote.example/db','postgresql:///db','host=127.0.0.1 dbname=x','postgresql://127.0.0.1/','sqlite:///tmp/db','postgresql://127.0.0.1/nestly?host=remote.example','postgresql://127.0.0.1/unrelated'])
def test_restore_verifier_refuses_hosted_or_ambiguous_targets(value):
    with pytest.raises(ValueError):local_url(value)

def test_restore_comparison_detects_lost_records_sequences_and_immutable_guards():
    source={'tables':{'orders':{'rows':2,'hmac_sha256':'a'}},'sequences':{'orders_id_seq':[2,True]},'schema':{'triggers':'guard'}}
    target={'tables':{'orders':{'rows':1,'hmac_sha256':'b'}},'sequences':{'orders_id_seq':[1,True]},'schema':{'triggers':'missing'}}
    assert len(compare(source,target))==3
    assert compare(source,source)==[]

def test_reports_cannot_be_written_inside_repository(tmp_path):
    root=tmp_path/'checkout';root.mkdir();(root/'.git').mkdir()
    with pytest.raises(ValueError):private_output(root/'report.json',{})

def test_reports_never_overwrite_previous_evidence(tmp_path):
    path=tmp_path/'private.json';private_output(path,{'matched':True})
    with pytest.raises(FileExistsError):private_output(path,{})

def test_only_reviewed_index_cast_variants_are_equivalent():
    from scripts.verify_local_restore import canonical_index_definition,_INDEX_PREFIX,_ARRAY_CAST,_ELEMENT_CAST
    original=_INDEX_PREFIX+_ARRAY_CAST+")))"
    restored=_INDEX_PREFIX+_ELEMENT_CAST+")))"
    assert canonical_index_definition(restored)==original
    for changed in [restored.replace("'exception'", "'delivered'"),restored.replace('UNIQUE INDEX','INDEX'),restored.replace('batch_id IS NULL','batch_id IS NOT NULL'),restored.replace('(runner_id)','(point_id)'),restored.replace('::text','::citext'),restored.replace('public.delivery_delivery','other.delivery_delivery')]:
        assert canonical_index_definition(changed)==changed
        assert canonical_index_definition(changed)!=original
