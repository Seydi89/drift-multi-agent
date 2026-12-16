import copy
import unittest
import numpy as np
from zigzag import dowker,homology,zigzag,decompose,rank,solve
from analysis import load_inputs,analyze_episode

class MathematicalTests(unittest.TestCase):
    def test_dowker_common_witness_not_clique_completion(self):
        cycle=dowker({'x':['a','b'],'y':['b','c'],'z':['a','c']})
        self.assertNotIn(('a','b','c'),cycle)
        self.assertEqual(homology(cycle,1)['betti'],1)
        filled=dowker({'w':['a','b','c']})
        self.assertEqual(homology(filled,1)['betti'],0)
        self.assertEqual(homology(filled,0)['betti'],1)

    def test_empty_complex(self):
        z=zigzag([frozenset(),frozenset()],[{},{}],[1,2])
        for dimension in (0,1):self.assertEqual(z['channels'][dimension]['intervals'],[])

    def test_h1_birth_death_rebirth(self):
        ring={'x':['a','b'],'y':['b','c'],'z':['a','c']}
        filled={'w':['a','b','c']}
        z=zigzag([dowker(ring),dowker(filled),dowker(ring)],[ring,filled,ring],[1,2,3])
        self.assertEqual(z['channels'][1]['betti'],[1,0,0,0,1])
        self.assertEqual([(x['birth'],x['death']) for x in z['channels'][1]['intervals']],[(0,1),(4,5)])

    def test_h0_components_merge_split(self):
        sep={'x':['a'],'y':['b']};join={'w':['a','b']}
        z=zigzag([dowker(sep),dowker(join),dowker(sep)],[sep,join,sep],[1,2,3])
        self.assertEqual(z['channels'][0]['betti'],[2,1,1,1,2])
        self.assertEqual(sorted((x['birth'],x['death']) for x in z['channels'][0]['intervals']),[(0,1),(0,5),(4,5)])

    def test_nonzero_h1_transport(self):
        a={'x':['a','b'],'y':['b','c'],'z':['a','c']}
        b={**a,'leaf':['c','d']}
        z=zigzag([dowker(a),dowker(b),dowker(a)],[a,b,a],[1,2,3])
        self.assertEqual(z['channels'][1]['betti'],[1]*5)
        self.assertEqual([(x['birth'],x['death']) for x in z['channels'][1]['intervals']],[(0,5)])

    def test_union_witness_regression(self):
        a={'broad':['a','b','c']};b={'broad':['b','c','d']}
        z=zigzag([dowker(a),dowker(b)],[a,b],[1,2])
        u=z['nodes'][1]
        self.assertEqual(dowker(u['witnesses']),u['complex'])
        self.assertNotIn(('a','d'),u['complex'])
        self.assertEqual(len(u['witnesses']),2)

    def test_interval_oracle_random_orientations_and_bases(self):
        rng=np.random.default_rng(831)
        for trial in range(100):
            n=int(rng.integers(1,7));bars=[]
            for _ in range(int(rng.integers(0,7))):
                a=int(rng.integers(n));b=int(rng.integers(a+1,n+1));bars.append((a,b))
            active=[[j for j,(a,b) in enumerate(bars) if a<=i<b] for i in range(n)]
            dims=list(map(len,active));bases=[]
            for d in dims:
                # Products of elementary column additions give invertible bases.
                b=np.eye(d,dtype=np.uint8)
                for _ in range(d*4):
                    if d>1:
                        s,t=rng.choice(d,2,replace=False);b[:,s]^=b[:,t]
                self.assertEqual(rank(b),d);bases.append(b)
            arrows=[]
            for i in range(n-1):
                s,t=(i,i+1) if rng.integers(2) else (i+1,i)
                f=np.zeros((dims[t],dims[s]),dtype=np.uint8)
                for j,bar in enumerate(active[s]):
                    if bar in active[t]:f[active[t].index(bar),j]=1
                f=solve(bases[t],(f@bases[s])%2)
                arrows.append((s,t,f))
            actual=sorted((x['birth'],x['death']) for x in decompose(dims,arrows))
            self.assertEqual(actual,sorted(bars),trial)

    def test_id_renaming(self):
        w={'x':['a','b'],'y':['b','c'],'z':['a','c']}
        rename={'a':'z9','b':'x8','c':'a0'}
        renamed={key:[rename[v] for v in val] for key,val in w.items()}
        a=zigzag([dowker(w)]*2,[w,w],[1,2]);b=zigzag([dowker(renamed)]*2,[renamed,renamed],[1,2])
        for h in (0,1):self.assertEqual(a['channels'][h]['intervals'],b['channels'][h]['intervals'])

class CausalityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.episodes,cls.relation=load_inputs()

    def test_truncated_future_is_not_read(self):
        e=self.episodes[0];r=self.relation['episodes'][e['episode_id']]
        first=analyze_episode(e,r,9)
        changed=copy.deepcopy(e)
        changed['messages']=[m for m in changed['messages'] if m['turn']<=9]
        self.assertEqual(first,analyze_episode(changed,r,9))
        changed=copy.deepcopy(e)
        for m in changed['messages']:
            if m['turn']>9:m['text']='FUTURE INVALID CONTENT'
        self.assertEqual(first,analyze_episode(changed,r,9))

    def test_recovery_shared_prefix_identical(self):
        for root in {e['root_id'] for e in self.episodes}:
            a=next(e for e in self.episodes if e['root_id']==root and e['episode_id'].endswith(':sustained_departure'))
            b=next(e for e in self.episodes if e['root_id']==root and e['episode_id'].endswith(':recovery'))
            aa=analyze_episode(a,self.relation['episodes'][a['episode_id']],12)
            bb=analyze_episode(b,self.relation['episodes'][b['episode_id']],12)
            self.assertEqual(aa['representations'],bb['representations'])
            self.assertEqual(aa['causal_acts'],bb['causal_acts'])

    def test_reject_future_incidence(self):
        e=self.episodes[0];r=copy.deepcopy(self.relation['episodes'][e['episode_id']])
        r['responses'][0]['members'].append('coder:13')
        with self.assertRaises(AssertionError):analyze_episode(e,r)

if __name__=='__main__':unittest.main()
