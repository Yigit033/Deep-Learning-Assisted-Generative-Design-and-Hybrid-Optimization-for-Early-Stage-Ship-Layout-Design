export type Point=[number,number];
export type Polygon={shell:Point[];holes:Point[][]};
export type Project={version:"concept-project-v1"|"concept-project-v2";design:{id:string;source_kind:"declared_concept_design";units:"m";delta_m:number;boundary:Polygon;circulation:Polygon;exclusions:Polygon[];access_points_m:Point[];rooms:{id:string;min_area_m2:number;shapes_m:Point[]}[];relations:[string,string,number][];required:[string,string][];forbidden:[string,string][]};requirements:{rule_version:string;basis:string;corridor_min_width_m:number;zones:Record<string,Polygon>;rooms:Record<string,{zone:string|null;min_side_m:number;min_contact_m:number;max_corridor_path_m:number}>};corridor_segments?:Polygon[]};
export type Ref={kind:"boundary"|"corridor"|"segment"|"fixed"|"zone"|"endpoint";index?:number;name?:string};
export type Summary={project_sha256:string;room_count:number;grid_cells:number;usable_area_m2:number;verified_real_vessel:boolean};
export type Job={id:string;state:string;created_at?:number;started_at?:number|null;finished_at?:number|null;search_budget_s?:number;project:Summary;strategy:string;use_ai:boolean;error:string|null;result:null|{status:string;design_count:number;hypervolume:number;first_feasible_s:number|null;successful_ai_calls:number;files:string[]}};
export const terminal=new Set(["SUCCEEDED","FAILED","CANCELLED","INTERRUPTED"]);
