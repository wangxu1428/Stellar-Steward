"""Independent start-time enumeration for small shipyard stress tests."""
from pathlib import Path
import sys,itertools,random,unittest
if not __package__:sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from research.arrival14 import anchor,envelope


def fixture():
    day='2250.01.01'
    frame=dict(date=day,resources={k:dict(stock=500,net=10) for k in
        ('minerals','energy','food','alloys','rare_crystals','trade','consumer_goods')})
    frame['resources']['alloys'].update(stock=470.24647,net=32.26156)
    return (frame,dict(date=day,naval_cap=197,naval_used=119,physics=64,engineering=71,society=67),
            dict(date=day,base_shipyard_slots=3))


class ArrivalLimits(unittest.TestCase):
    def test_2250_bill(self):
        s=anchor(*fixture(),months=24)
        self.assertEqual((s['stock'][3],s['income'][3]),(470246,32261))
        def vary(t,q):return envelope(s|dict(travel_days=t,queue_days=q),151)
        self.assertEqual([vary(t,0)['max_arrivals'] for t in (0,30,60,90,91,92)],[5,4,3,3,3,0])
        self.assertEqual(vary(60,60)['max_arrivals'],0)
        self.assertEqual(vary(0,0)['first_failed_bill']['resource'],'A')
        self.assertEqual(envelope(s,720)['max_arrivals'],10)
        self.assertEqual(envelope(s|dict(slots=0),151)['max_arrivals'],0)
        self.assertIsNone(envelope(s|dict(income=[-1000000]*7),151)['max_arrivals'])
        with self.assertRaises(ValueError):anchor(*fixture(),months=24,lanes=4)
        a,b,c=fixture()
        with self.assertRaises(ValueError):anchor(a,b|dict(date='2240.01.01'),c,months=24)

    def test_exhaustive_reference(self):
        rng=random.Random(41)
        for i in range(120):
            s=anchor(*fixture(),months=12,travel=rng.randrange(61),backlog=rng.randrange(35),lanes=rng.randrange(1,4))
            s.update(build_days=rng.choice((29,30,31,60,61)),ship_unlock_month=rng.randrange(3))
            s['stock'][3]=rng.randrange(720000)
            s['income'][3]=rng.randrange(-5000,66000)
            s['cap_room']=rng.randrange(26)
            deadline=rng.randrange(90,181)
            limit=s['cap_room']//5
            best=None
            for count in range(limit,-1,-1):
                days=[day for day in range(0,deadline+1,30) if
                     day>=s['queue_days'] and day>=s['ship_unlock_month']*30 and
                     day+s['build_days']+s['travel_days']<=deadline]
                for seq in itertools.combinations_with_replacement(days,count):
                    if any(sum(d<=t<d+s['build_days'] for d in seq)>s['slots'] for t in seq):continue
                    if all(s['stock'][3]+(t//30)*s['income'][3]-sum(
                            (s['ship_cost'][3] if t>=d else 0)+s['ship_upkeep'][3]*max(
                            0,t//30-(d+s['build_days'])//30) for d in seq)>=0 for t in range(0,deadline+1,30)):
                        best=count
                        break
                if best is not None:break
            self.assertEqual(envelope(s,deadline)['max_arrivals'],best,(s,deadline))


if __name__=='__main__':unittest.main()
