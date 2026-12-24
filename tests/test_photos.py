import copy,unittest,urllib.error
from unittest.mock import Mock,patch
from backend.photos import validate_required,queries,SearchBudget

def photo(n):
    return {'url':'https://upload.wikimedia.org/p'+str(n)+'.jpg','source_url':'https://commons.wikimedia.org/wiki/File:p'+str(n)+'.jpg','license':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/','credit':'Photographer','alt':'Actual subject','caption':'Related technology, not company premises.'}

class PhotoTests(unittest.TestCase):
    def test_vocabulary_prompt_includes_terms_from_superseded_editions(self):
        from backend.freshness import prompt_history
        self.assertIn('benchmark',prompt_history({'terms':['consulate'],'all_term_keys':['benchmark']})['all_term_keys'])
    def edition(self):
        return {'sections':[{'name':name,'items':[{'id':name+str(i),'image':photo(i+offset)} for i in range(5)]} for name,offset in [('World Today',0),('Startup Radar',5)]]}
    def test_one_missing_story_photo_blocks_even_with_nine_other_photos(self):
        e=self.edition();e['sections'][1]['items'][3].pop('image')
        with self.assertRaisesRegex(ValueError,'Startup Radar3'):validate_required(e)
    def test_complete_coverage_accepts_ten_unique_licensed_photos(self):
        self.assertEqual(validate_required(self.edition())['covered'],10)
    def test_an_unreachable_required_photo_blocks_publication(self):
        fetch=Mock(side_effect=OSError('Image unavailable'))
        with self.assertRaises(OSError):validate_required(self.edition(),fetch=fetch)
    def test_known_cropped_and_full_original_are_the_same_recent_photo(self):
        from backend.freshness import photo_id
        self.assertEqual(photo_id({'source_url':'https://commons.wikimedia.org/wiki/File:I-Limb.jpg'}),photo_id({'source_url':'https://commons.wikimedia.org/wiki/File:I-Limb_(2608250622).jpg'}))
    def test_duplicate_and_unlicensed_photos_cannot_fill_slots(self):
        e=self.edition();e['sections'][1]['items'][0]['image']=copy.deepcopy(e['sections'][0]['items'][0]['image'])
        with self.assertRaisesRegex(ValueError,'Duplicate'):validate_required(e)
        e=self.edition();e['sections'][0]['items'][0]['image']['license']='All rights reserved'
        with self.assertRaisesRegex(ValueError,'missing'):validate_required(e)
    def test_a_retained_current_photo_does_not_allow_reusing_it_for_another_story(self):
        from backend.freshness import photo_id
        e=self.edition();a=e['sections'][0]['items'][0];key=photo_id(a['image']);previous={'used_images':[key]}
        with self.assertRaisesRegex(ValueError,'Recently used'):validate_required(e,previous)
        self.assertEqual(validate_required(e,previous,{a['id']:key})['covered'],10)
    def test_context_queries_follow_the_actual_sector(self):
        self.assertIn('restaurant dining room',queries({'headline':'SPICE foodtech funding','source_ids':[]},{}))
        self.assertNotIn('computer server racks',queries({'headline':'SPICE foodtech funding','source_ids':[]},{}))
        self.assertIn('myoelectric hand',queries({'headline':'BionIT bionic prosthetics','source_ids':[]},{}))
    def test_photo_search_stops_on_rate_limit_and_never_uses_another_identity(self):
        fetch=Mock(side_effect=urllib.error.HTTPError('https://api.openverse.org/',429,'quota',{},None));budget=SearchBudget(fetch,32)
        with self.assertRaises(urllib.error.HTTPError):budget('https://api.openverse.org/v1/images/')
        with self.assertRaises(TimeoutError):budget('https://api.openverse.org/v1/images/')
        self.assertEqual(fetch.call_count,1)
    def test_photo_refresh_preserves_audited_words_and_sources(self):
        from backend.refresh_photos import prepare
        from backend.media_review import body_digest
        e=self.edition();e['automation']={'evidence_audit':{'status':'completed','source_policy':'public-platforms-v1'}};e['sources']=[]
        row={'payload':e,'published_at':'2026-12-23T20:00:00Z'}
        with patch('backend.refresh_photos.attach_photos'):
            result=prepare(row,{},Mock(),{'max_photo_lookups':32})
        result['edition']['automation']=copy.deepcopy(e['automation'])
        self.assertEqual(body_digest(result['edition']),body_digest(e));self.assertEqual(result['usage']['calls'],0)
class OptionalPhotoTests(unittest.TestCase):
    def test_partial_photos_are_allowed_and_cached_mode_is_forwarded(self):
        from backend.refresh_photos import prepare
        edition={'sections':[{'name':'World Today','items':[{'id':'a','headline':'Story'}]}],'sources':[],'automation':{'evidence_audit':{'status':'completed','source_policy':'public-platforms-v1'}}}
        with patch('backend.refresh_photos.attach_photos') as attach:
            result=prepare({'payload':edition,'published_at':'2026-12-24T06:00:00Z'},{},Mock(),{'max_photo_lookups':32,'cached_photo_enrichment':True})
        self.assertTrue(attach.call_args.kwargs['cached_only'])
        self.assertEqual(result['usage']['required_coverage']['covered'],0)
        self.assertEqual(result['usage']['calls'],0)
        self.assertEqual(result['edition']['sections'],edition['sections'])
if __name__=='__main__':unittest.main()
