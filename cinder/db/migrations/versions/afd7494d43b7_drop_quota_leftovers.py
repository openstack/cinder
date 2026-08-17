# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

"""Drop quota leftovers

Revision ID: afd7494d43b7
Revises: 385d1313da9a
Create Date: 2026-09-28 15:00:43.985245
"""

from alembic import op
from oslo_db.sqlalchemy import utils as db_utils

# revision identifiers, used by Alembic.
revision = 'afd7494d43b7'
down_revision = '385d1313da9a'
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    # SQLite doesn't support dropping columns, so we use a workaround
    if connection.engine.name == 'sqlite':
        with op.batch_alter_table('reservations') as batch_op:
            batch_op.drop_index(op.f('ix_reservations_allocated_id'))
            batch_op.drop_column('allocated_id')
        with op.batch_alter_table('quotas') as batch_op:
            batch_op.drop_column('allocated')

    else:
        # The foreign key is unnamed and Cinder doesn't set a naming
        # convention, so the name was decided by the DB engine on
        #  creation, and each engine uses a different convention, so we
        # find out the name.
        fk_name = db_utils.get_foreign_key_constraint_name(
            connection, 'reservations', 'allocated_id')
        op.drop_constraint(fk_name, 'reservations', type_='foreignkey')

        # Find out the name of the index as well
        indexes_names = db_utils.get_indexes(connection, 'reservations')
        index_name = [idx['name']
                      for idx in indexes_names
                      if idx['column_names'] == ['allocated_id']]
        # There HAS to be an index, but just to be safe...
        if index_name:
            # Use op.f to indicate that the index name already has the
            # naming convention applied to it.
            op.drop_index(op.f(index_name[0]), table_name='reservations')

        op.drop_column('reservations', 'allocated_id')
        op.drop_column('quotas', 'allocated')
