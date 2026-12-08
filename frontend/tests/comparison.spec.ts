import {test,expect} from "@playwright/test";
import {footprintDifference,rankPublished,physicalPoint} from "../src/comparison";
import type {Alternative,Room} from "../src/resultModel";
import {DEFAULT} from "../src/preferences";
test("comparison math: normalized weights, missing assessments, true footprint changes",()=>{
 const r:Room={id:"a",x:0,y:0,w:2,h:2,access:[0,2],zone:null};
 expect(footprintDifference([r],[{...r,access:[1,2]}])).toEqual({footprint:0,access:1});
 expect(footprintDifference([r],[{...r,x:1}]).footprint).toBeCloseTo(2/3);
 expect(()=>footprintDifference([r],[{...r,id:"b"}])).toThrow();
 const make=(id:string,n:number)=>({id,objectives:[4,8],gap:2,assessment:{losses:{relationship_access:n,worst_path_ratio:.2,compactness:.4,contiguous_reserve:.8,room_occupancy:.6}}}) as Alternative;
 const a=make("A",.1),b=make("B",.5);
 const ranked=rankPublished([b,a,{id:"missing"} as Alternative],{...DEFAULT.weights,relationship_access:1,worst_path_ratio:0,contiguous_reserve:0});
 expect(ranked.map(x=>x.alternative.id)).toEqual(["A","B"]);expect(ranked[0].score).toBeCloseTo(.1);
 expect(physicalPoint(a,.5)).toEqual({x:2,y:2});
 expect(rankPublished([a],{relationship_access:0,worst_path_ratio:0,compactness:0,contiguous_reserve:0,room_occupancy:0})).toEqual([]);
});
