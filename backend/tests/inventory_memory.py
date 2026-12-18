"""Transactional in-memory double for domain tests; real MongoDB tests remain separate."""
import copy
from types import SimpleNamespace
from bson import ObjectId
from pymongo.errors import DuplicateKeyError
from app.models.inventory import InventoryMovement


def field_values(doc, path):
    parts = path.split('.')
    values = [doc]
    for part in parts:
        expanded = []
        for value in values:
            if isinstance(value, list):
                expanded.extend(item[part] for item in value if isinstance(item, dict) and part in item)
            elif isinstance(value, dict) and part in value:
                expanded.append(value[part])
        values = expanded
    return values


def matches(doc, query):
    for key, value in query.items():
        if key == '$or':
            if not any(matches(doc, clause) for clause in value): return False
            continue
        values = field_values(doc, key)
        if isinstance(value, dict) and any(k.startswith('$') for k in value):
            for op, expected in value.items():
                if op == '$exists': ok = bool(values) == expected
                elif op == '$in': ok = any(v in expected for v in values)
                elif op == '$gte': ok = any(v >= expected for v in values)
                elif op == '$lt': ok = any(v < expected for v in values)
                elif op == '$ne': ok = all(v != expected for v in values)
                else: raise NotImplementedError(op)
                if not ok: return False
        elif value not in values:
            return False
    return True


def set_field(doc, key, value):
    parts = key.split('.')
    for part in parts[:-1]: doc = doc.setdefault(part, {})
    doc[parts[-1]] = value


class Cursor:
    def __init__(self, documents): self.documents = copy.deepcopy(documents)
    def sort(self, *args): return self
    def skip(self, count): self.documents = self.documents[count:]; return self
    def limit(self, count): self.documents = self.documents[:count]; return self
    async def to_list(self, *args, **kwargs): return copy.deepcopy(self.documents)


class Collection:
    def __init__(self, db, name): self.db, self.name = db, name
    @property
    def documents(self): return self.db.data.setdefault(self.name, [])
    def with_options(self, **kwargs): return self
    async def index_information(self):
        return {name: {'unique': True} for name in ['idx_unique_inventory_manual_request', 'idx_unique_movement_id',
                'idx_unique_inventory_opening', 'idx_unique_inventory_sale', 'idx_unique_inventory_cancellation']}
    async def find_one(self, query, projection=None, **kwargs):
        doc = next((copy.deepcopy(doc) for doc in self.documents if matches(doc, query)), None)
        if doc and projection and projection.get('_id') == 0: doc.pop('_id', None)
        return doc
    def find(self, query, projection=None, **kwargs): return Cursor([d for d in self.documents if matches(d, query)])
    async def count_documents(self, query): return sum(matches(d, query) for d in self.documents)
    async def insert_one(self, doc, **kwargs):
        if self.db.fail_on == self.name: raise RuntimeError('forced insert failure')
        if self.name == 'inventory_movements':
            InventoryMovement(**{k: v for k, v in doc.items() if k != '_id'})
            for existing in self.documents:
                same_line = all(existing[k] == doc[k] for k in ['actor_id', 'request_id', 'sku', 'movement_type'])
                same_manual = (doc['movement_type'] in ('receipt', 'adjustment') and
                               existing['movement_type'] in ('receipt', 'adjustment') and
                               all(existing[k] == doc[k] for k in ['actor_id', 'request_id']))
                same_event = (doc['movement_type'] in ('opening', 'sale', 'cancellation') and
                              all(existing[k] == doc[k] for k in ['sku', 'movement_type', 'order_code']))
                if same_line or same_manual or same_event: raise DuplicateKeyError('duplicate ledger event')
        if self.name == 'products' and any(d['sku'] == doc['sku'] for d in self.documents): raise DuplicateKeyError('duplicate sku')
        doc.setdefault('_id', ObjectId())
        self.documents.append(copy.deepcopy(doc))
        return SimpleNamespace(inserted_id=doc['_id'])
    async def update_one(self, query, update, **kwargs):
        for doc in self.documents:
            if matches(doc, query):
                old = copy.deepcopy(doc)
                for key, value in update.get('$set', {}).items(): set_field(doc, key, value)
                for key, value in update.get('$inc', {}).items(): set_field(doc, key, doc.get(key, 0) + value)
                return SimpleNamespace(matched_count=1, modified_count=int(old != doc))
        return SimpleNamespace(matched_count=0, modified_count=0)

    async def find_one_and_update(self, query, update, projection=None, return_document=False, **kwargs):
        original = await self.find_one(query, projection)
        if original is None:
            return None
        document = next(doc for doc in self.documents if matches(doc, query))
        await self.update_one(query, update, **kwargs)
        if not return_document:
            return original
        return {key: copy.deepcopy(value) for key, value in document.items() if not projection or projection.get(key, 1)}
    async def delete_one(self, query, **kwargs):
        for doc in self.documents:
            if matches(doc, query): self.documents.remove(doc); return SimpleNamespace(deleted_count=1)
        return SimpleNamespace(deleted_count=0)


class MemoryDatabase:
    def __init__(self):
        self.data, self.fail_on = {}, None
        for name in ('products', 'orders', 'users', 'locations', 'inventory_movements', 'product_price_history'):
            self.data[name] = []
            setattr(self, name, Collection(self, name))
        self.client = self
    async def start_session(self):
        db = self
        class Session:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            async def with_transaction(self, callback, **kwargs):
                snapshot = copy.deepcopy(db.data)
                try: return await callback(self)
                except Exception:
                    db.data = snapshot
                    raise
        return Session()
