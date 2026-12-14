from .models import CatalogItem, PromotionType
# User-provided SAMPLE catalog; GTIN and tax classifications not certified.
_ROWS = [
("MILK-01","4008400111011","Bio Weidemilch 3,8% 1L","Molkerei",149,700,0,1035,18,"NONE",0),
("COLA-06","5449000000996","Cola Classic 1,5L Einweg","Getraenke",179,1900,25,1545,22,"MULTI_BUY_3_FOR_2",0),
("WATER-6PK","4012345000123","Mineralwasser Medium 6x1,5L Pack","Getraenke",349,1900,150,9250,80,"NONE",0),
("BREAD-01","4001234567890","Steinofen Bauernbrot 750g","Backwaren",299,700,0,750,25,"NONE",0),
("PASTA-01","8076800195057","Spaghetti No.5 500g","Trockensortiment",129,700,0,512,12,"MULTI_BUY_3_FOR_2",0),
("COFFEE-01","4006067084218","Caffe Crema Ganze Bohne 1kg","Kaffee & Tee",1499,700,0,1025,20,"PERCENT_OFF",10),
("CHEESE-01","4011122334455","Allgaeuer Bergkaese 250g","Kuehlung",349,700,0,260,10,"NONE",0),
("APPLES-01","4022233445566","Elstar Tafelapfel 1kg Schale","Obst & Gemuese",279,700,0,1020,45,"NONE",0),
("DETERGENT-01","4015000961234","Vollwaschmittel Pulver 1,35kg","Drogerie",649,1900,0,1410,25,"NONE",0),
("STEAK-PREMIUM","4099988776655","Dry-Aged Entrecote 400g","Frischetheke",1690,700,0,415,15,"NONE",0),
]
DEFAULT_RETAIL_CATALOG = [CatalogItem(sku_id="SKU-"+s,gtin_ean=e,name=n,category=c,unit_price_cents=p,vat_rate_bps=v,pfand_cents=d,nominal_weight_g=w,weight_tolerance_g=t,promo_type=PromotionType(pr),promo_value=pv) for s,e,n,c,p,v,d,w,t,pr,pv in _ROWS]
class CatalogService:
    def __init__(self,items=None,source=None):
        self.source=source or ("sample" if items is None else "custom")
        self.by_sku={i.sku_id:i for i in (DEFAULT_RETAIL_CATALOG if items is None else items)}
    def get(self,sku): return self.by_sku[sku]
    def list_all(self): return list(self.by_sku.values())
