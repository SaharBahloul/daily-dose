"""Public completeness checks shared by delivery verification and recovery."""
import copy
from datetime import datetime
from backend.schedule_gate import PARIS

# Order: World, Startups, Trends, Career, Earnings, Vocabulary, Facts.
FULL={'minimums':(5,4,1,1,0,5,2),'reading':2,'regions':None,'articles':None}
# A day with fewer verified items is published with what passed every check,
# then topped up. Each of the five reader sections must still have content.
PARTIAL={'minimums':(3,2,0,0,0,3,1),'reading':1,'regions':2,'articles':10}
# Additions to an edition that is already live have no quota of their own.
TOPUP={'minimums':(0,0,0,0,0,0,0),'reading':0,'regions':0,'articles':0}
TOPUP_HOURS=4

def meets(counts,floors):
    return len(counts)==7 and all(n>=m for n,m in zip(counts,floors['minimums'])) and counts[2]+counts[3]>=floors['reading'] and counts[6]<=2

def section_counts(payload):
    from backend.automation import normalize_sections
    return [len(s['items']) for s in normalize_sections(copy.deepcopy(payload))['sections']]

def _reader(payload,floors):
    try:return meets(section_counts(payload),floors)
    except (ValueError,TypeError,KeyError):return False

def complete_reader(payload):return _reader(payload,FULL)

def readable(payload):return _reader(payload,PARTIAL)

def current_publication(row,now):
    try:
        today=now.astimezone(PARIS).date().isoformat()
        stamp=datetime.fromisoformat(row['published_at'].replace('Z','+00:00'))
        return row.get('edition_date')==today and stamp.tzinfo is not None and stamp<=now and stamp.astimezone(PARIS).date().isoformat()==today and readable(row['payload'])
    except (ValueError,TypeError,KeyError,AttributeError):return False

def first_section_stamp(payload):
    return min(datetime.fromisoformat(s['updated_at'].replace('Z','+00:00')) for s in payload['sections'] if s.get('updated_at'))

def needs_topup(row,now):
    """True for a live but incomplete current edition, during a bounded window."""
    try:
        if not current_publication(row,now) or complete_reader(row['payload']):return False
        return 0<=(now-first_section_stamp(row['payload'])).total_seconds()<=TOPUP_HOURS*3600
    except (ValueError,TypeError,KeyError,AttributeError):return False
