# Copyright (c) 2025 NetApp, Inc. All rights reserved.
#
#    Licensed under the Apache License, Version 2.0 (the "License"); you may
#    not use this file except in compliance with the License. You may obtain
#    a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
#    WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
#    License for the specific language governing permissions and limitations
#    under the License.

import copy
import unittest
from unittest import mock
from unittest.mock import patch
import uuid

import ddt

from cinder.tests.unit import test
from cinder.tests.unit.volume.drivers.netapp.dataontap.client import (
    fakes as fake_client)
from cinder.tests.unit.volume.drivers.netapp.dataontap import fakes as fake
from cinder.volume.drivers.netapp.dataontap.client import api as netapp_api
from cinder.volume.drivers.netapp.dataontap.client import client_cmode
from cinder.volume.drivers.netapp.dataontap.client import client_cmode_rest
from cinder.volume.drivers.netapp.dataontap.client \
    import client_cmode_rest_asar2
from cinder.volume.drivers.netapp.dataontap.client.client_cmode_rest_asar2 \
    import RestClientASAr2
from cinder.volume.drivers.netapp import utils as netapp_utils

CONNECTION_INFO = {'hostname': 'hostname',
                   'transport_type': 'https',
                   'port': 443,
                   'username': 'admin',
                   'password': 'passw0rd',
                   'vserver': 'fake_vserver',
                   'ssl_cert_path': 'fake_ca',
                   'api_trace_pattern': 'fake_regex',
                   'private_key_file': 'fake_private_key.pem',
                   'certificate_file': 'fake_cert.pem',
                   'ca_certificate_file': 'fake_ca_cert.crt',
                   'certificate_host_validation': 'False',
                   'is_disaggregated': 'True',  # ASA r2 is disaggregated
                   }


@ddt.ddt
class NetAppRestCmodeASAr2ClientTestCase(test.TestCase):

    def setUp(self):
        super(NetAppRestCmodeASAr2ClientTestCase, self).setUp()

        # Setup Client mocks
        self.mock_object(client_cmode.Client, '_init_ssh_client')
        # store the original reference so we can call it later in
        # test__get_cluster_nodes_info
        self.original_get_cluster_nodes_info = (
            client_cmode.Client._get_cluster_nodes_info)
        self.mock_object(client_cmode.Client, '_get_cluster_nodes_info',
                         return_value=fake.HYBRID_SYSTEM_NODES_INFO)
        self.mock_object(client_cmode.Client, 'get_ontap_version',
                         return_value=(9, 16, 1))
        self.mock_object(client_cmode.Client,
                         'get_ontapi_version',
                         return_value=(0, 0))

        # Setup RestClient mocks
        self.mock_object(client_cmode_rest.RestClient, '_init_ssh_client')

        self.original_get_cluster_nodes_info = (
            client_cmode_rest.RestClient._get_cluster_nodes_info)

        if not hasattr(client_cmode_rest.RestClient,
                       '_get_cluster_nodes_info'):
            setattr(client_cmode_rest.RestClient,
                    '_get_cluster_nodes_info',
                    None)
        self.original_get_cluster_nodes_info = (
            client_cmode_rest.RestClient._get_cluster_nodes_info)

        self.mock_object(client_cmode_rest.RestClient,
                         '_get_cluster_nodes_info',
                         return_value=fake.HYBRID_SYSTEM_NODES_INFO)
        self.mock_object(client_cmode_rest.RestClient, 'get_ontap_version',
                         return_value=(9, 16, 1))

        # Setup ASA r2 specific mocks
        self.mock_object(RestClientASAr2, '_init_ssh_client')
        self.mock_object(RestClientASAr2, '_get_cluster_nodes_info',
                         return_value=fake.HYBRID_SYSTEM_NODES_INFO)
        self.mock_object(RestClientASAr2, 'get_ontap_version',
                         return_value=(9, 16, 1))

        with mock.patch.object(RestClientASAr2,
                               'get_ontap_version',
                               return_value=(9, 16, 1)):
            self.client = RestClientASAr2(**CONNECTION_INFO)

        self.client.ssh_client = mock.MagicMock()
        self.client.connection = mock.MagicMock()
        self.connection = self.client.connection

        self.vserver = CONNECTION_INFO['vserver']
        self.fake_volume = str(uuid.uuid4())
        self.fake_lun = str(uuid.uuid4())
        self.su_uuid = str(uuid.uuid4())
        self.snap_uuid = str(uuid.uuid4())

    def _mock_api_error(self, code='fake'):
        return mock.Mock(side_effect=netapp_api.NaApiError(code=code))

    def test_initialization(self):
        """Test ASA r2 client initialization."""
        self.assertIsInstance(self.client, RestClientASAr2)
        self.assertIsInstance(self.client,
                              client_cmode_rest.RestClient)

    def test_init_asar2_features(self):
        """Test ASA r2 specific features initialization."""
        # Test that _init_asar2_features is called during initialization
        with mock.patch.object(RestClientASAr2,
                               '_init_asar2_features') as mock_init:
            with mock.patch.object(RestClientASAr2,
                                   'get_ontap_version',
                                   return_value=(9, 16, 1)):
                RestClientASAr2(**CONNECTION_INFO)

                mock_init.assert_called_once()

    @ddt.data(True, False)
    def test_get_ontapi_version(self, cached):
        """Test that ASA r2 returns (0, 0) for ONTAPI version."""
        result = self.client.get_ontapi_version(cached=cached)
        expected = (0, 0)
        self.assertEqual(expected, result)

    def test_getattr_missing_method(self):
        """Test __getattr__ behavior for missing methods."""
        result = getattr(self.client, 'nonexistent_method', None)
        self.assertIsNone(result)

    def test_send_request_inherits_from_parent(self):
        """Test that send_request inherits behavior from parent class."""
        expected = 'fake_response'
        mock_get_records = self.mock_object(
            self.client, 'get_records',
            mock.Mock(return_value=expected))

        res = self.client.send_request(
            fake_client.FAKE_ACTION_ENDPOINT, 'get',
            body=fake_client.FAKE_BODY,
            query=fake_client.FAKE_HTTP_QUERY, enable_tunneling=False)

        self.assertEqual(expected, res)
        mock_get_records.assert_called_once_with(
            fake_client.FAKE_ACTION_ENDPOINT,
            fake_client.FAKE_HTTP_QUERY, False, 10000)

    def test_send_request_post_inherits_from_parent(self):
        """Test that send_request POST inherits behavior from parent class."""
        expected = (201, 'fake_response')
        mock_invoke = self.mock_object(
            self.client.connection, 'invoke_successfully',
            mock.Mock(return_value=expected))

        res = self.client.send_request(
            fake_client.FAKE_ACTION_ENDPOINT, 'post',
            body=fake_client.FAKE_BODY,
            query=fake_client.FAKE_HTTP_QUERY, enable_tunneling=False)

        self.assertEqual(expected[1], res)
        mock_invoke.assert_called_once_with(
            fake_client.FAKE_ACTION_ENDPOINT, 'post',
            body=fake_client.FAKE_BODY,
            query=fake_client.FAKE_HTTP_QUERY, enable_tunneling=False)

    @ddt.data(
        {'enable_tunneling': True},
        {'enable_tunneling': False}
    )
    @ddt.unpack
    def test_get_records_inherits_from_parent(self, enable_tunneling):
        """Test that get_records inherits behavior from parent class."""
        api_responses = [
            (200, fake_client.VOLUME_GET_ITER_RESPONSE_REST_PAGE),
            (200, fake_client.VOLUME_GET_ITER_RESPONSE_REST_PAGE),
            (200, fake_client.VOLUME_GET_ITER_RESPONSE_REST_LAST_PAGE),
        ]

        self.mock_object(
            self.client.connection, 'invoke_successfully',
            side_effect=copy.deepcopy(api_responses))

        query = {
            'fields': 'name'
        }

        result = self.client.get_records(
            '/storage/volumes/', query=query,
            enable_tunneling=enable_tunneling,
            max_page_length=10)

        num_records = result['num_records']
        self.assertEqual(28, num_records)
        self.assertEqual(28, len(result['records']))

        expected_records = []
        expected_records.extend(api_responses[0][1]['records'])
        expected_records.extend(api_responses[1][1]['records'])
        expected_records.extend(api_responses[2][1]['records'])

        self.assertEqual(expected_records, result['records'])

    def test_send_ems_log_message_inherits_from_parent(self):
        """Test send_ems_log_message inherits behavior"""
        message_dict = {
            'computer-name': '25-dev-vm',
            'event-source': 'Cinder driver NetApp_iSCSI_ASAr2_direct',
            'app-version': 'dummy app version',
            'category': 'provisioning',
            'log-level': '5',
            'auto-support': 'false',
            'event-id': '1',
            'event-description':
                '{"pools": {"vserver": "vserver_name",'
                + '"aggregates": [], "flexvols": ["flexvol_01"]}}'
        }

        body = {
            'computer_name': message_dict['computer-name'],
            'event_source': message_dict['event-source'],
            'app_version': message_dict['app-version'],
            'category': message_dict['category'],
            'severity': 'notice',
            'autosupport_required': message_dict['auto-support'] == 'true',
            'event_id': message_dict['event-id'],
            'event_description': message_dict['event-description'],
        }

        self.mock_object(self.client, '_get_ems_log_destination_vserver',
                         return_value='vserver_name')
        self.mock_object(self.client, 'send_request')

        self.client.send_ems_log_message(message_dict)

        self.client.send_request.assert_called_once_with(
            '/support/ems/application-logs', 'post', body=body)

    def test_inheritance_all_parent_methods_available(self):
        """Test that ASA r2 client has access to all parent methods."""
        # Test that common parent methods are available
        parent_methods = [
            'send_request', 'get_records', 'send_ems_log_message'
        ]

        for method_name in parent_methods:
            self.assertTrue(hasattr(self.client, method_name),
                            f"Method {method_name} should be available")
            self.assertTrue(callable(getattr(self.client, method_name)),
                            f"Method {method_name} should be callable")

    def test_asar2_specific_ontapi_not_supported(self):
        """Test that ASA r2 specifically doesn't support ONTAPI."""
        # This is a key differentiator for ASA r2
        result = self.client.get_ontapi_version()
        self.assertEqual((0, 0), result)

        # No change for cached version
        result_cached = self.client.get_ontapi_version(cached=True)
        self.assertEqual((0, 0), result_cached)

    def test_disaggregated_platform_connection_info(self):
        """Test ASA r2 client works with disaggregated platform settings."""
        # Verify the connection info includes disaggregated flag
        self.assertEqual('True', CONNECTION_INFO['is_disaggregated'])

        # Test that client can be initialized with disaggregated settings
        disaggregated_info = CONNECTION_INFO.copy()
        disaggregated_info['is_disaggregated'] = 'True'

        with mock.patch.object(RestClientASAr2, 'get_ontap_version',
                               return_value=(9, 18, 1)):
            client = RestClientASAr2(**disaggregated_info)
            self.assertIsInstance(client, RestClientASAr2)

    def test_get_cluster_info_success(self):
        """Test successful cluster info retrieval."""
        expected_response = fake_client.GET_CLUSTER_INFO_RESPONSE_REST

        self.mock_object(self.client, 'send_request',
                         return_value=expected_response)

        result = self.client.get_cluster_info()

        expected_query = {'fields': 'name,disaggregated'}
        self.client.send_request.assert_called_once_with(
            '/cluster', 'get', query=expected_query, enable_tunneling=False)
        self.assertEqual(expected_response, result)

    def test_get_cluster_info_exception(self):
        """Test exception handling during cluster info retrieval."""
        self.mock_object(self.client, 'send_request',
                         side_effect=Exception("API error"))

        result = self.client.get_cluster_info()

        expected_query = {'fields': 'name,disaggregated'}
        self.client.send_request.assert_called_once_with(
            '/cluster', 'get', query=expected_query, enable_tunneling=False)
        self.assertIsNone(result)

    def test_get_cluster_info_empty_response(self):
        """Test cluster info retrieval with empty response."""
        self.mock_object(self.client, 'send_request',
                         return_value={})

        result = self.client.get_cluster_info()

        expected_query = {'fields': 'name,disaggregated'}
        self.client.send_request.assert_called_once_with(
            '/cluster', 'get', query=expected_query, enable_tunneling=False)
        self.assertEqual({}, result)

    def test_get_cluster_info_netapp_api_error(self):
        """Test NetApp API error handling during cluster info retrieval."""
        self.mock_object(self.client, 'send_request',
                         side_effect=netapp_api.NaApiError("NetApp API error"))

        result = self.client.get_cluster_info()

        expected_query = {'fields': 'name,disaggregated'}
        self.client.send_request.assert_called_once_with(
            '/cluster', 'get', query=expected_query, enable_tunneling=False)
        self.assertIsNone(result)

    def test_get_aggregate_disk_types_success(self):
        """Test successful aggregate disk types retrieval."""
        expected_response =\
            fake_client.GET_AGGREGATE_STORAGE_TYPES_RESPONSE_REST

        self.mock_object(self.client, 'send_request',
                         return_value=expected_response)

        result = self.client.get_aggregate_disk_types()

        expected_query = {'fields': 'name,block_storage.storage_type'}
        self.client.send_request.assert_called_once_with(
            '/storage/aggregates', 'get', query=expected_query,
            enable_tunneling=False)
        # Should return array of storage types
        self.assertEqual(['ssd'], result)

    def test_get_aggregate_disk_types_multiple_records(self):
        """Test aggregate disk types retrieval with multiple records."""
        expected_response =\
            fake_client.GET_AGGREGATE_STORAGE_TYPES_MULTIPLE_RESPONSE_REST

        self.mock_object(self.client, 'send_request',
                         return_value=expected_response)

        result = self.client.get_aggregate_disk_types()

        expected_query = {'fields': 'name,block_storage.storage_type'}
        self.client.send_request.assert_called_once_with(
            '/storage/aggregates', 'get', query=expected_query,
            enable_tunneling=False)
        # Should return array with all storage types including duplicates
        self.assertEqual(['ssd', 'ssd'], result)

    def test_get_aggregate_disk_types_empty_records(self):
        """Test aggregate disk types retrieval with empty records."""
        expected_response =\
            fake_client.GET_AGGREGATE_STORAGE_TYPES_EMPTY_RESPONSE_REST

        self.mock_object(self.client, 'send_request',
                         return_value=expected_response)

        result = self.client.get_aggregate_disk_types()

        expected_query = {'fields': 'name,block_storage.storage_type'}
        self.client.send_request.assert_called_once_with(
            '/storage/aggregates', 'get', query=expected_query,
            enable_tunneling=False)
        self.assertIsNone(result)

    def test_get_aggregate_disk_types_missing_block_storage(self):
        """Test aggregate disk types retrieval with missing block_storage."""
        response = {
            "records": [
                {
                    "uuid": "3e5e2865-af43-4d82-a808-8a7222cf0369",
                    "name": "dataFA_2_p0_i1",
                    # missing block_storage field
                }
            ],
            "num_records": 1
        }

        self.mock_object(self.client, 'send_request',
                         return_value=response)

        result = self.client.get_aggregate_disk_types()

        expected_query = {'fields': 'name,block_storage.storage_type'}
        self.client.send_request.assert_called_once_with(
            '/storage/aggregates', 'get', query=expected_query,
            enable_tunneling=False)

        self.assertEqual([], result)

    def test_get_aggregate_disk_types_missing_storage_type(self):
        """Test aggregate disk types retrieval with missing storage_type."""
        response = {
            "records": [
                {
                    "uuid": "3e5e2865-af43-4d82-a808-8a7222cf0369",
                    "name": "dataFA_2_p0_i1",
                    "block_storage": {
                        "primary": {
                            "disk_class": "solid_state",
                            "disk_type": "ssd"
                        }
                        # missing storage_type field
                    }
                }
            ],
            "num_records": 1
        }

        self.mock_object(self.client, 'send_request',
                         return_value=response)

        result = self.client.get_aggregate_disk_types()

        expected_query = {'fields': 'name,block_storage.storage_type'}
        self.client.send_request.assert_called_once_with(
            '/storage/aggregates', 'get', query=expected_query,
            enable_tunneling=False)

        self.assertEqual([], result)

    def test_get_aggregate_disk_types_netapp_api_error(self):
        """Test NetApp API error handling."""
        self.mock_object(self.client, 'send_request',
                         side_effect=netapp_api.NaApiError("NetApp API error"))

        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.get_aggregate_disk_types)

        expected_query = {'fields': 'name,block_storage.storage_type'}
        self.client.send_request.assert_called_once_with(
            '/storage/aggregates', 'get', query=expected_query,
            enable_tunneling=False)

    def test_get_performance_counter_info_not_supported(self):
        """Performance counter info raises NetAppDriverException."""
        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.get_performance_counter_info,
                          'system', 'cpu_busy')

    def test_get_performance_instance_uuids_not_supported(self):
        """Performance instance UUIDs raises NetAppDriverException."""
        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.get_performance_instance_uuids,
                          'system', 'node1')

    def test_get_performance_counters_not_supported(self):
        """Performance counters raises NetAppDriverException."""
        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.get_performance_counters,
                          'system', ['uuid1'], ['cpu_busy'])

    def test_create_lun(self):
        metadata = copy.deepcopy(fake_client.LUN_GET_ITER_RESULT[0])
        name = fake.LUN_NAME
        size = 2048
        initial_size = size
        qos_policy_group_is_adaptive = False

        self.mock_object(self.client, '_validate_qos_policy_group')
        self.mock_object(self.client, 'send_request')

        body = {
            'name': name,
            'space.size': str(initial_size),
            'os_type': metadata['OsType'],
            'qos_policy.name': fake.QOS_POLICY_GROUP_NAME
        }

        self.client.create_lun(
            fake.VOLUME_NAME, fake.LUN_NAME, size, metadata,
            qos_policy_group_name=fake.QOS_POLICY_GROUP_NAME,
            qos_policy_group_is_adaptive=qos_policy_group_is_adaptive)

        self.client.send_request.assert_called_once_with(
            '/storage/luns', 'post', body=body)

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_create_lun_handles_qos_policy(self, mock_send_request):
        mock_send_request.return_value = None

        self.client.create_lun(fake_client.VOLUME_NAME,
                               fake_client.LUN_NAME,
                               1024,
                               {"OsType": "linux"},
                               qos_policy_group_name=(
                                   fake.QOS_POLICY_GROUP_NAME),
                               )

        mock_send_request.assert_called_once_with(
            '/storage/luns', 'post', body={
                'name': fake_client.LUN_NAME.replace("-", "_"),
                'space.size': '1024',
                'os_type': 'linux',
                'qos_policy.name': fake.QOS_POLICY_GROUP_NAME
            }
        )

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_create_lun_raises_error_on_failure(self, mock_send_request):
        mock_send_request.side_effect = netapp_api.NaApiError
        self.assertRaises(
            netapp_api.NaApiError,
            self.client.create_lun,
            fake.VOLUME_NAME, fake.LUN_NAME, 1024, {"OsType": "linux"}
        )

    def test_node_metrics_feature_enabled(self):
        # NODE_METRICS is always on for ASA r2, unlike the parent client.
        self.assertTrue(bool(self.client.features.NODE_METRICS))
        self.assertFalse(bool(self.client.features.SYSTEM_METRICS))
        self.assertFalse(
            bool(self.client.features.SYSTEM_CONSTITUENT_METRICS))

    @ddt.data((9, 11, 1), (9, 12, 1), (9, 13, 1), (9, 17, 1))
    def test_node_metrics_feature_enabled_any_version(self, ontap_version):
        # NODE_METRICS is True at every version; ASA r2 has no version gate.
        with mock.patch.object(RestClientASAr2, 'get_ontap_version',
                               return_value=ontap_version):
            client = RestClientASAr2(**CONNECTION_INFO)
        self.assertTrue(bool(client.features.NODE_METRICS))
        self.assertFalse(bool(client.features.SYSTEM_METRICS))
        self.assertFalse(bool(client.features.SYSTEM_CONSTITUENT_METRICS))

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_destroy_lun(self, mock_send_request):
        mock_send_request.return_value = None
        self.client.config = mock.Mock()
        self.client.config.netapp_clone_split_timeout = 300
        self.mock_object(self.client, '_get_storage_unit_uuid')
        self.mock_object(self.client, 'wait_for_split_to_complete')
        self.mock_object(self.client, '_get_clone_uuids',
                         mock.Mock(return_value=[]))
        self.client.destroy_lun(fake.LUN_PATH, force=True)
        lun_name = self.client._get_backend_storage_unit(
            fake.LUN_PATH
        )

        mock_send_request.assert_called_once_with(
            '/storage/luns', 'delete', query={
                'name': lun_name,
                'allow_delete_while_mapped': 'true',
            }
        )

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_destroy_lun_marks_for_deletion_when_clones_exist(
            self, mock_send_request):
        # A LUN that still has clones is renamed. The split is not started.
        error = netapp_api.NaApiError()
        error.code = netapp_api.EDELETE_SPLIT_CLONE
        self.client.config = mock.Mock()
        self.client.config.netapp_clone_split_timeout = 300
        self.mock_object(self.client, '_get_storage_unit_uuid',
                         mock.Mock(return_value=self.su_uuid))
        self.mock_object(self.client, 'wait_for_split_to_complete')
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.LUN_NAME
        )
        self.client.volume_clone_split_start = mock.Mock()
        mock_send_request.side_effect = [error, None]

        self.client.destroy_lun(fake.LUN_PATH, force=True)

        self.client.volume_clone_split_start.assert_not_called()
        self.assertEqual(mock_send_request.call_count, 2)
        mock_send_request.assert_called_with(
            f'/storage/luns/{self.su_uuid}', 'patch',
            body={
                'name': (client_cmode_rest_asar2.DELETED_PREFIX
                         + fake.LUN_NAME),
            }
        )

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_destroy_lun_handles_non_forced_deletion(self, mock_send_request):
        mock_send_request.return_value = None
        self.client.config = mock.Mock()
        self.client.config.netapp_clone_split_timeout = 300
        self.mock_object(self.client, '_get_storage_unit_uuid')
        self.mock_object(self.client, 'wait_for_split_to_complete')
        self.mock_object(self.client, '_get_clone_uuids',
                         mock.Mock(return_value=[]))

        self.client.destroy_lun(fake.LUN_PATH, force=False)
        lun_name = self.client._get_backend_storage_unit(
            fake.LUN_PATH
        )

        mock_send_request.assert_called_once_with(
            '/storage/luns', 'delete', query={
                'name': lun_name,
            }
        )

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_destroy_lun_raises_error_on_failure(self, mock_send_request):
        mock_send_request.side_effect = netapp_api.NaApiError
        self.client.config = mock.Mock()
        self.client.config.safe_get = mock.Mock(return_value=10)
        self.assertRaises(
            netapp_api.NaApiError,
            self.client.destroy_lun,
            fake.LUN_PATH, force=True,
        )

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_create_namespace(self, mock_send_request):
        self.client.create_namespace(fake_client.VOLUME_NAME,
                                     fake_client.NAMESPACE_NAME,
                                     2048, {'OsType': 'linux'}
                                     )

        mock_send_request.assert_called_once_with(
            '/storage/namespaces', 'post', body={
                'name': fake_client.NAMESPACE_NAME,
                'space.size': '2048',
                'os_type': 'linux'
            }
        )

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_destroy_namespace(self, mock_send_request):
        self.client.config = mock.Mock()
        self.client.config.netapp_clone_split_timeout = 300
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.NAMESPACE_NAME)
        self.mock_object(self.client, '_get_storage_unit_uuid')
        self.mock_object(self.client, 'wait_for_split_to_complete')
        self.mock_object(self.client, '_get_clone_uuids',
                         mock.Mock(return_value=[]))
        self.client.destroy_namespace(fake.PATH_NAMESPACE, force=True)
        mock_send_request.assert_called_once_with(
            '/storage/namespaces', 'delete', query={
                'name': fake.NAMESPACE_NAME,
                'svm': self.client.vserver,
                'allow_delete_while_mapped': 'true'
            }
        )

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_destroy_namespace_marks_for_deletion_when_clones_exist(
            self, mock_send_request):
        error = netapp_api.NaApiError()
        error.code = netapp_api.EDELETE_SPLIT_CLONE
        self.client.config = mock.Mock()
        self.client.config.netapp_clone_split_timeout = 300
        self.mock_object(self.client, '_get_storage_unit_uuid',
                         mock.Mock(return_value=self.su_uuid))
        self.mock_object(self.client, 'wait_for_split_to_complete')
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.NAMESPACE_NAME
        )
        self.client.volume_clone_split_start = mock.Mock()
        mock_send_request.side_effect = [error, None]

        self.client.destroy_namespace(fake.PATH_NAMESPACE, force=True)

        # Splitting is left to the periodic cleanup task.
        self.client.volume_clone_split_start.assert_not_called()
        self.assertEqual(mock_send_request.call_count, 2)
        mock_send_request.assert_called_with(
            f'/storage/namespaces/{self.su_uuid}', 'patch',
            body={
                'name': (client_cmode_rest_asar2.DELETED_PREFIX
                         + fake.NAMESPACE_NAME),
            }
        )

    @ddt.data(
        ['clone-uuid-1'],
        ['clone-uuid-1', 'clone-uuid-2', 'clone-uuid-3'],
    )
    def test_cleanup_namespace_starts_splits_without_waiting(self, clones):
        """A marked namespace that still has clones is split, not deleted."""
        mock_send_request = self.mock_object(self.client, 'send_request')
        mock_get_clones = self.mock_object(
            self.client, '_get_clone_uuids', mock.Mock(return_value=clones))
        self.client.volume_clone_split_start = mock.Mock()

        deleted_name = (client_cmode_rest_asar2.DELETED_PREFIX
                        + fake.NAMESPACE_NAME)
        self.client._delete_marked_storage_unit({
            'name': deleted_name,
            'uuid': self.su_uuid,
            'type': 'namespace',
        })

        # Clones keep the name from before the deleted prefix was added.
        mock_get_clones.assert_called_once_with(
            storage_unit_name=fake.NAMESPACE_NAME)
        self.assertEqual(len(clones),
                         self.client.volume_clone_split_start.call_count)
        self.client.volume_clone_split_start.assert_has_calls(
            [mock.call(clone) for clone in clones], any_order=True)
        mock_send_request.assert_not_called()

    @ddt.data(
        ('namespace', '/storage/namespaces', True),
        ('lun', '/storage/luns', False),
    )
    @ddt.unpack
    def test_cleanup_storage_unit_deletes_when_no_clones(
            self, unit_type, endpoint, include_svm):
        """A marked storage unit with no clones is deleted."""
        mock_send_request = self.mock_object(self.client, 'send_request')
        self.mock_object(
            self.client, '_get_clone_uuids', mock.Mock(return_value=[]))
        self.client.volume_clone_split_start = mock.Mock()

        deleted_name = (client_cmode_rest_asar2.DELETED_PREFIX
                        + fake.NAMESPACE_NAME)
        self.client._delete_marked_storage_unit({
            'name': deleted_name,
            'uuid': self.su_uuid,
            'type': unit_type,
        })

        self.client.volume_clone_split_start.assert_not_called()
        expected_query = {
            'name': deleted_name,
            'allow_delete_while_mapped': 'true',
        }
        if include_svm:
            expected_query['svm'] = self.vserver
        mock_send_request.assert_called_once_with(
            endpoint, 'delete', query=expected_query)

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.map_lun')
    def test_map_lun(self, mock_super_map_lun):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.LUN_NAME
        )
        mock_super_map_lun.return_value = 'result'

        result = self.client.map_lun(fake.LUN_PATH, 'igroup1', 42)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.LUN_PATH
        )
        mock_super_map_lun.assert_called_once_with(fake.LUN_NAME,
                                                   'igroup1',
                                                   42)
        self.assertEqual(result, 'result')

    @mock.patch('cinder.volume.drivers.netapp.dataontap.'
                'client.client_cmode_rest.RestClient.get_lun_map')
    def test_get_lun_map(self, mock_super_get_lun_map):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.LUN_NAME)
        mock_super_get_lun_map.return_value = [
            {'initiator-group': 'igroup1', 'lun-id': 1, 'vserver': 'svm1'}
        ]

        result = self.client.get_lun_map(fake.LUN_NAME)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.LUN_NAME
        )
        mock_super_get_lun_map.assert_called_once_with(fake.LUN_NAME)
        self.assertEqual(result, [
            {'initiator-group': 'igroup1', 'lun-id': 1, 'vserver': 'svm1'}
        ])

    @mock.patch('cinder.volume.drivers.netapp.dataontap.'
                'client.client_cmode_rest.RestClient.unmap_lun')
    def test_unmap_lun(self, mock_super_unmap_lun):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.LUN_NAME
        )
        self.client.unmap_lun(fake.LUN_NAME, fake.IGROUP1, )
        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.LUN_NAME
        )
        mock_super_unmap_lun.assert_called_once_with(
            fake.LUN_NAME, fake.IGROUP1
        )

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.get_lun_by_args')
    def test_get_lun_by_args_with_path(self, mock_super_get_lun_by_args):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.LUN_NAME
        )
        mock_super_get_lun_by_args.return_value = 'result'

        path_arg = {'path': fake.LUN_PATH}
        result = self.client.get_lun_by_args(path=path_arg)

        self.client._get_backend_storage_unit.assert_called_once_with(
            path_arg
        )
        self.assertEqual(path_arg['path'], fake.LUN_NAME)
        mock_super_get_lun_by_args.assert_called_once_with(path=path_arg)
        self.assertEqual(result, 'result')

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.get_lun_by_args')
    def test_get_lun_by_args_without_path(self, mock_super_get_lun_by_args):
        mock_super_get_lun_by_args.return_value = 'result'
        result = self.client.get_lun_by_args(path=None)
        mock_super_get_lun_by_args.assert_called_once_with(path=None)
        self.assertEqual(result, 'result')

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.map_namespace')
    def test_maps_namespace(self, mock_super_map_namespace):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.NAMESPACE_NAME
        )
        mock_super_map_namespace.return_value = 'namespace-uuid'

        result = self.client.map_namespace(fake.PATH_NAMESPACE, fake.SUBSYSTEM)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.PATH_NAMESPACE
        )
        mock_super_map_namespace.assert_called_once_with(
            fake.NAMESPACE_NAME, fake.SUBSYSTEM
        )
        self.assertEqual(result, 'namespace-uuid')

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.map_namespace')
    def test_maps_namespace_with_path_containing_hyphens(
            self, mock_super_map_namespace):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value='name_space_2')
        mock_super_map_namespace.return_value = 'uuid-2'

        result = self.client.map_namespace('/vol/vol1/name-space-2',
                                           'subsystem2')

        self.client._get_backend_storage_unit.assert_called_once_with(
            '/vol/vol1/name-space-2')
        mock_super_map_namespace.assert_called_once_with(
            'name_space_2', 'subsystem2')
        self.assertEqual(result, 'uuid-2')

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.unmap_namespace')
    def test_unmaps_namespace_with_valid_path_and_subsystem(
            self, mock_super_unmap_namespace):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.NAMESPACE_NAME)

        self.client.unmap_namespace(fake.PATH_NAMESPACE, fake.SUBSYSTEM)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.PATH_NAMESPACE
        )
        mock_super_unmap_namespace.assert_called_once_with(
            fake.NAMESPACE_NAME, fake.SUBSYSTEM
        )

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.unmap_namespace')
    def test_unmaps_namespace_with_path_containing_special_characters(
            self, mock_super_unmap_namespace):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value='namespace_special')

        self.client.unmap_namespace('/vol/vol1/namespace-special',
                                    'subsystem2')

        self.client._get_backend_storage_unit.assert_called_once_with(
            '/vol/vol1/namespace-special')
        mock_super_unmap_namespace.assert_called_once_with(
            'namespace_special',
            'subsystem2'
        )

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.get_namespace_map')
    def test_get_namespace_map(self, mock_super_get_namespace_map):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.NAMESPACE_NAME
        )
        mock_super_get_namespace_map.return_value = {
            'namespace_map': 'details'}

        result = self.client.get_namespace_map(fake.PATH_NAMESPACE)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.PATH_NAMESPACE
        )
        mock_super_get_namespace_map.assert_called_once_with(
            fake.NAMESPACE_NAME)
        self.assertEqual(result, {'namespace_map': 'details'})

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.get_namespace_map')
    def test_get_namespace_map_with_path_containing_special_characters(
            self, mock_super_get_namespace_map):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value='namespace_special')
        mock_super_get_namespace_map.return_value = {
            'namespace_map': 'special_details'}

        result = self.client.get_namespace_map('/vol/vol1/namespace-special')

        self.client._get_backend_storage_unit.assert_called_once_with(
            '/vol/vol1/namespace-special')
        mock_super_get_namespace_map.assert_called_once_with(
            'namespace_special')
        self.assertEqual(result, {
            'namespace_map': 'special_details'
        })

    @mock.patch('cinder.volume.drivers.netapp.dataontap.client.'
                'client_cmode_rest.RestClient.get_namespace_map')
    def test_returns_none_when_namespace_map_not_found(
            self, mock_super_get_namespace_map):
        mock_super_get_namespace_map.return_value = None
        result = self.client.get_namespace_map('/vol/vol1/namespace3')

        mock_super_get_namespace_map.assert_called_once_with('namespace3')
        self.assertIsNone(result)

    @mock.patch(
        'cinder.volume.drivers.netapp.dataontap.client.'
        'client_cmode_rest_asar2.RestClientASAr2._lun_update_by_path')
    def test_resizes_lun(self, mock_lun_update_by_path):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.LUN_NAME)

        self.client.do_direct_resize(fake.LUN_PATH, 10)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.LUN_PATH)
        mock_lun_update_by_path.assert_called_once_with(
            fake.LUN_NAME, {'name': fake.LUN_NAME, 'space.size': 10})

    @mock.patch(
        'cinder.volume.drivers.netapp.dataontap.client.'
        'client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_resizes_lun_by_uuid(self, mock_send_request):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.LUN_NAME)

        self.client.do_direct_resize(fake.LUN_PATH, 10, uuid=fake.UUID1)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.LUN_PATH)
        mock_send_request.assert_called_once_with(
            '/storage/luns/%s' % fake.UUID1, 'patch',
            body={'space.size': 10})

    @mock.patch(
        'cinder.volume.drivers.netapp.dataontap.client.'
        'client_cmode_rest_asar2.RestClientASAr2._lun_update_by_path')
    def test_resize_lun_with_invalid_path(self, mock_lun_update_by_path):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=None)
        self.assertRaises(
            netapp_utils.NetAppDriverException,
            self.client.do_direct_resize, '/vol/vol1/invalid_lun', 53)
        self.client._get_backend_storage_unit.assert_called_once_with(
            '/vol/vol1/invalid_lun')
        mock_lun_update_by_path.assert_not_called()

    @mock.patch('cinder.volume.drivers.netapp.dataontap.'
                'client.client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_resizes_namespace(self, mock_send_request):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=fake.NAMESPACE_NAME)

        self.client.namespace_resize(fake.PATH_NAMESPACE, fake.SIZE)

        self.client._get_backend_storage_unit.assert_called_once_with(
            fake.PATH_NAMESPACE)
        mock_send_request.assert_called_once_with(
            '/storage/namespaces',
            'patch',
            body={'space.size': fake.SIZE},
            query={'name': fake.NAMESPACE_NAME}
        )

    def test_get_lun_sizes_by_volume(self):
        volume_name = fake_client.VOLUME_NAME
        query = {
            'svm.name': fake_client.VSERVER_NAME,
            'fields': 'space.size,name'
        }
        response = fake_client.LUN_GET_ITER_REST
        expected_result = []
        for lun in fake_client.LUN_GET_ITER_RESULT:
            expected_result.append({
                'size': lun['Size'],
                'path': lun['Path'],
            })

        self.mock_object(self.client,
                         'send_request',
                         return_value=response)

        luns = self.client.get_lun_sizes_by_volume(volume_name)

        self.assertEqual(expected_result, luns)
        self.assertEqual(2, len(luns))
        self.client.send_request.assert_called_once_with(
            '/storage/luns/', 'get', query=query)

    def test_get_lun_sizes_by_volume_no_records(self):
        volume_name = fake_client.VOLUME_NAME
        vserver = fake_client.VSERVER_NAME
        query = {
            'svm.name': vserver,
            'fields': 'space.size,name'
        }
        response = fake_client.NO_RECORDS_RESPONSE_REST

        self.mock_object(self.client,
                         'send_request',
                         return_value=response)

        luns = self.client.get_lun_sizes_by_volume(volume_name)

        self.assertEqual([], luns)
        self.client.send_request.assert_called_once_with(
            '/storage/luns/', 'get', query=query)

    def test_get_namespace_sizes_by_volume(self):
        response = fake_client.GET_NAMESPACE_RESPONSE_REST

        fake_query = {
            'svm.name': fake_client.VSERVER_NAME,
            'fields': 'space.size,name'
        }

        expected_result = [
            {
                'path': '/vol/fake_vol_001/test',
                'size': 999999,
            },
            {
                'path': '/vol/fake_vol_002/test',
                'size': 8888888,
            },
        ]

        self.mock_object(self.client, 'send_request', return_value=response)

        result = self.client.get_namespace_sizes_by_volume('fake_volume')

        self.client.send_request.assert_called_once_with(
            '/storage/namespaces', 'get', query=fake_query)
        self.assertEqual(expected_result, result)

    def test_get_namespace_sizes_by_volume_no_response(self):
        response = fake_client.NO_RECORDS_RESPONSE_REST

        fake_query = {
            'svm.name': fake_client.VSERVER_NAME,
            'fields': 'space.size,name'
        }

        self.mock_object(self.client, 'send_request', return_value=response)

        result = self.client.get_namespace_sizes_by_volume('fake_volume')

        self.client.send_request.assert_called_once_with(
            '/storage/namespaces', 'get', query=fake_query)
        self.assertEqual([], result)

    @mock.patch('cinder.volume.drivers.netapp.dataontap.'
                'client.client_cmode_rest_asar2.RestClientASAr2.send_request')
    def test_resize_namespace_with_invalid_path(self, mock_send_request):
        self.client._get_backend_storage_unit = mock.Mock(
            return_value=None)
        self.client.namespace_resize('/vol/vol1/invalid_namespace', 5368)
        self.client._get_backend_storage_unit.assert_called_once_with(
            '/vol/vol1/invalid_namespace')
        mock_send_request.assert_not_called()

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2, 'send_request')
    def test_get_vserver_aggregates_returns_names(self, mock_send_request):
        self.client.vserver = 'svm1'

        mock_send_request.return_value = {
            'records': [
                {
                    'name': 'svm1',
                    'uuid': 'uuid-1234',
                    'aggregates': [
                        {'name': 'aggr1'},
                        {'name': 'aggr2'},
                        {'name': None},
                    ],
                },
                {
                    'name': 'other',
                    'uuid': 'uuid-other',
                    'aggregates': [{'name': 'aggrX'}],
                },
            ]
        }

        result = self.client.get_vserver_aggregates()

        self.assertEqual(['aggr1', 'aggr2'], result)
        mock_send_request.assert_called_once_with(
            '/svm/svms',
            'get',
            query={
                'name': 'svm1',
                'fields': 'name,uuid,aggregates',
                'return_timeout': 30,
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_vserver_aggregates_falls_back_when_svm_not_found(
            self, mock_send_request):
        # Simulate a configured SVM name that doesn't exist
        # in the response
        self.client.vserver = 'missing-svm'

        # Mock the REST response: only another SVM ("other") with aggrX
        mock_send_request.return_value = {
            'num_records': 1,
            'records': [
                {'name': 'other', 'aggregates': [{'name': 'aggrX'}]},
            ],
        }

        result = self.client.get_vserver_aggregates()

        self.assertEqual(['aggrX'], result)

        # Ensure we called the right ONTAP REST endpoint and query
        mock_send_request.assert_called_once_with(
            '/svm/svms',
            'get',
            query={
                'name': 'missing-svm',
                'fields': 'name,uuid,aggregates',
                'return_timeout': 30,
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_vserver_aggregates_empty_response_from_svm_detail(
            self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.return_value = ['unexpected']

        # testtools.TestCase.assertRaises requires the callable style
        self.assertRaises(
            netapp_utils.NetAppDriverException,
            self.client.get_vserver_aggregates,
        )

        mock_send_request.assert_called_once_with(
            '/svm/svms',
            'get',
            query={
                'name': 'svm1',
                'fields': 'name,uuid,aggregates',
                'return_timeout': 30,
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_vserver_aggregates_raises_exception_fetching_svm(
            self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.side_effect = Exception('exception occurred')

        self.assertRaises(
            netapp_utils.NetAppDriverException,
            self.client.get_vserver_aggregates,
        )

        mock_send_request.assert_called_once_with(
            '/svm/svms',
            'get',
            query={
                'name': 'svm1',
                'fields': 'name,uuid,aggregates',
                'return_timeout': 30,
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2, 'send_request')
    def test_retrieves_storage_availability_zones_successfully(
            self, mock_send_request):
        mock_send_request.return_value = {
            'records': [{'name': 'zone1'},
                        {'name': 'zone2'},
                        {'name': 'zone3'}]
        }

        result = self.client.get_storage_availability_zones()

        self.assertEqual(['zone1', 'zone2', 'zone3'], result)
        mock_send_request.assert_called_once_with(
            '/storage/availability-zones',
            'get',
            query={'fields': 'name'},
            enable_tunneling=False,
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_handles_no_storage_availability_zones(self, mock_send_request):
        mock_send_request.return_value = {'records': []}

        result = self.client.get_storage_availability_zones()

        self.assertEqual([], result)
        mock_send_request.assert_called_once_with(
            '/storage/availability-zones',
            'get',
            query={'fields': 'name'},
            enable_tunneling=False,
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_exception_get_storage_availability_zones_invalid_response(
            self, mock_send_request):
        mock_send_request.return_value = "invalid_response"

        self.assertRaises(
            netapp_utils.NetAppDriverException,
            self.client.get_storage_availability_zones,
        )

        mock_send_request.assert_called_once_with(
            '/storage/availability-zones',
            'get',
            query={'fields': 'name'},
            enable_tunneling=False,
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_exception_get_storage_availability_zones_request_failure(
            self, mock_send_request):
        mock_send_request.side_effect = Exception("Request failed")

        self.assertRaises(
            netapp_utils.NetAppDriverException,
            self.client.get_storage_availability_zones,
        )

        mock_send_request.assert_called_once_with(
            '/storage/availability-zones',
            'get',
            query={'fields': 'name'},
            enable_tunneling=False,
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_namespace_sizes_by_svm_no_records(self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.return_value = {
            'num_records': '0',
            'records': [],
        }

        result = self.client.get_namespace_sizes_by_svm()

        self.assertEqual([], result)
        mock_send_request.assert_called_once_with(
            '/storage/namespaces',
            'get',
            query={
                'svm.name': 'svm1',
                'fields': 'space.size,name',
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_namespace_sizes_by_svm_invalid_size(self, mock_send_request):
        mock_send_request.return_value = {
            'num_records': 1,
            'records': [
                {'name': 'ns-bad', 'space': {'size': 'not-a-number'}},
            ],
        }

        result = self.client.get_namespace_sizes_by_svm()

        expected = [
            {'path': 'ns-bad', 'size': 0},
        ]
        self.assertEqual(expected, result)

        mock_send_request.assert_called_once_with(
            '/storage/namespaces',
            'get',
            query={'svm.name': self.client.vserver,
                   'fields': 'space.size,name'},
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_namespace_sizes_by_svm_with_records(self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.return_value = {
            'num_records': 2,
            'records': [
                {
                    'name': 'ns1',
                    'space': {'size': 1234},
                },
                {
                    'name': 'ns2',
                    'space': {'size': 5678},
                },
            ],
        }

        result = self.client.get_namespace_sizes_by_svm()

        expected = [
            {'path': 'ns1', 'size': 1234.0},
            {'path': 'ns2', 'size': 5678.0},
        ]
        self.assertEqual(expected, result)
        mock_send_request.assert_called_once_with(
            '/storage/namespaces',
            'get',
            query={
                'svm.name': 'svm1',
                'fields': 'space.size,name',
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_storage_units_by_svm_success(self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.return_value = {
            'num_records': 2,
            'records': [
                {
                    'name': 'su1',
                    'uuid': 'uuid-1',
                    'space': {'size': 1234},
                },
                {
                    'name': 'su2',
                    'uuid': 'uuid-2',
                    'space': {'size': 5678},
                },
            ],
        }

        result = self.client.get_storage_units_by_svm(vserver='svm1')

        expected = [
            {
                'name': 'su1',
                'uuid': 'uuid-1',
                'provisioned-size': 1234,
                'type': None,
            },
            {
                'name': 'su2',
                'uuid': 'uuid-2',
                'provisioned-size': 5678,
                'type': None,
            },
        ]
        self.assertEqual(expected, result)
        mock_send_request.assert_called_once_with(
            '/storage/storage-units',
            'get',
            query={
                'svm.name': 'svm1',
                'fields': 'name,uuid,space.size,type',
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_storage_units_by_svm_empty_records(self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.return_value = {
            'num_records': 0,
            'records': [],
        }

        result = self.client.get_storage_units_by_svm(vserver='svm1')

        self.assertEqual([], result)
        mock_send_request.assert_called_once_with(
            '/storage/storage-units',
            'get',
            query={
                'svm.name': 'svm1',
                'fields': 'name,uuid,space.size,type',
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_storage_units_by_svm_handles_bad_entries(
            self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.return_value = {
            'num_records': 3,
            'records': [
                {
                    'name': 'su1',
                    'uuid': 'uuid-1',
                    'space': {'size': 10},
                },
                {
                    'name': 'su2',
                    'uuid': 'uuid-2',
                    # missing space -> size 0
                },
                {
                    'name': 'su3',
                    'uuid': 'uuid-3',
                    'space': {'size': 'not-an-int'},
                },
            ],
        }

        result = self.client.get_storage_units_by_svm(vserver='svm1')

        expected = [
            {
                'name': 'su1',
                'uuid': 'uuid-1',
                'provisioned-size': 10,
                'type': None,
            },
            {
                'name': 'su2',
                'uuid': 'uuid-2',
                'provisioned-size': 0,
                'type': None,
            },
            {
                'name': 'su3',
                'uuid': 'uuid-3',
                'provisioned-size': 0,
                'type': None,
            },
        ]
        self.assertEqual(expected, result)
        mock_send_request.assert_called_once_with(
            '/storage/storage-units',
            'get',
            query={
                'svm.name': 'svm1',
                'fields': 'name,uuid,space.size,type',
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_storage_units_by_svm_raises_on_non_dict_response(
            self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.return_value = ['unexpected']

        self.assertRaises(
            netapp_utils.NetAppDriverException,
            self.client.get_storage_units_by_svm,
            vserver='svm1',
        )
        mock_send_request.assert_called_once_with(
            '/storage/storage-units',
            'get',
            query={
                'svm.name': 'svm1',
                'fields': 'name,uuid,space.size,type',
            },
        )

    @mock.patch.object(client_cmode_rest_asar2.RestClientASAr2,
                       'send_request')
    def test_get_storage_units_by_svm_raises_on_request_failure(
            self, mock_send_request):
        self.client.vserver = 'svm1'
        mock_send_request.side_effect = Exception('failure')

        self.assertRaises(
            netapp_utils.NetAppDriverException,
            self.client.get_storage_units_by_svm,
            vserver='svm1',
        )
        mock_send_request.assert_called_once_with(
            '/storage/storage-units',
            'get',
            query={
                'svm.name': 'svm1',
                'fields': 'name,uuid,space.size,type',
            },
        )

    @patch.object(RestClientASAr2, '_get_storage_unit_uuid')
    @patch.object(RestClientASAr2, 'send_request')
    def test_create_snapshot(self, mock_send_request,
                             mock_get_storage_unit_uuid):
        mock_get_storage_unit_uuid.return_value = 'uuid123'
        storage_unit = fake_client.STORAGE_UNIT
        snapshot_name = 'snap1'

        self.client.create_snapshot(storage_unit, snapshot_name)
        mock_get_storage_unit_uuid.assert_called_once_with(
            fake_client.ONTAP_STORAGE_UNIT
        )
        expected_api = 'storage/storage-units/uuid123/snapshots'
        expected_body = {'name': snapshot_name}
        mock_send_request.assert_called_once_with(expected_api,
                                                  'post',
                                                  body=expected_body)

    @patch.object(RestClientASAr2, '_get_storage_unit_uuid')
    @patch.object(RestClientASAr2, 'send_request')
    def test_delete_snapshot_success(self, mock_send_request,
                                     mock_get_su_uuid):

        mock_get_su_uuid.return_value = 'su-uuid'
        snapshot_name = "snap1"

        self.client.delete_snapshot(fake_client.STORAGE_UNIT,
                                    'snap1')

        mock_get_su_uuid.assert_called_once_with(
            fake_client.ONTAP_STORAGE_UNIT)

        mock_send_request.assert_called_once_with(
            f'storage/storage-units/su-uuid/snapshots?name={snapshot_name}',
            'delete'
        )

    @patch.object(RestClientASAr2, '_get_storage_unit_uuid')
    def test_delete_snapshot_storage_unit_or_snapshot_not_found(
            self,
            mock_get_su_uuid,
    ):
        mock_get_su_uuid.side_effect = netapp_utils.NetAppDriverException(
            'Not found')

        result = self.client.delete_snapshot(fake_client.STORAGE_UNIT,
                                             "snap1"
                                             )

        # mock_log.error.assert_called_once()
        self.assertIsNone(result)

    @patch.object(RestClientASAr2, 'wait_for_split_to_complete')
    @patch.object(RestClientASAr2, 'send_request')
    @patch.object(RestClientASAr2, 'volume_clone_split_start')
    @patch.object(RestClientASAr2, '_get_clone_uuids')
    @patch.object(RestClientASAr2, '_get_snapshot_uuid')
    @patch.object(RestClientASAr2, '_get_storage_unit_uuid')
    def test_delete_locked_snapshot_marks_for_deletion(
            self, mock_get_su_uuid, mock_get_snapshot_uuid, mock_get_clones,
            mock_volume_split, mock_send_request, mock_wait_for_split):
        """A snapshot that has clones is renamed. The split is not started."""
        error = netapp_api.NaApiError('Snapshot not expired or is locked')
        error.code = netapp_api.ESNAPSHOT_EXPIRED_OR_LOCK
        mock_get_su_uuid.return_value = self.su_uuid
        mock_get_snapshot_uuid.return_value = 'snap-uuid'
        mock_send_request.side_effect = [error, None]

        self.client.delete_snapshot(fake_client.ONTAP_STORAGE_UNIT,
                                    'snap1')

        mock_get_clones.assert_not_called()
        mock_volume_split.assert_not_called()
        mock_wait_for_split.assert_not_called()
        self.assertEqual(2, mock_send_request.call_count)
        mock_send_request.assert_called_with(
            f'/storage/storage-units/{self.su_uuid}/snapshots/snap-uuid',
            'patch',
            body={'name': client_cmode_rest_asar2.DELETED_PREFIX + 'snap1'})

    @patch.object(RestClientASAr2, 'send_request')
    @patch.object(RestClientASAr2, '_get_storage_unit_uuid')
    def test_delete_raises_other_naapi_error(self, mock_get_su_uuid,
                                             mock_send_request):
        mock_get_su_uuid.return_value = self.su_uuid
        error = netapp_api.NaApiError('Some other error')
        error.message = 'Some other error'
        mock_send_request.side_effect = error

        self.assertRaises(netapp_api.NaApiError,
                          self.client.delete_snapshot,
                          fake_client.STORAGE_UNIT, 'snap1')

    @patch.object(RestClientASAr2, 'send_request')
    @patch.object(RestClientASAr2, '_get_backend_storage_unit')
    @patch.object(RestClientASAr2, '_get_storage_unit_uuid')
    def test_restore_snapshot_not_found(self, mock_get_snap_uuid,
                                        mock_get_backend,
                                        mock_send_request):
        mock_get_backend.return_value = 'test_lun'
        mock_get_snap_uuid.side_effect = netapp_utils.NetAppDriverException(
            'Could not find storage unit snapshot with name snap1.'
        )

        mock_send_request.return_value = (200, {})
        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.restore_snapshot,
                          fake_client.STORAGE_UNIT, 'snap1')

    @patch.object(RestClientASAr2, 'send_request')
    @patch.object(RestClientASAr2, '_get_backend_storage_unit')
    def test_create_volume_from_snapshot(self, mock_get_backend,
                                         mock_send_request):
        source = {
            'volume_name': 'source_vol',
            'name': 'snapshot1'
        }
        volume = {
            'name': 'dest_vol'
        }
        source_backend_name = 'backend_source_vol'
        dest_backend_name = 'backend_dest_vol'

        # Setup the mock to return backend names in order of calls
        mock_get_backend.side_effect = [dest_backend_name, source_backend_name]

        self.client.create_volume_from_snapshot(source, volume)

        # Assert _get_backend_storage_unit called for destination
        # and source volume names
        expected_calls = [
            unittest.mock.call(volume['name']),
            unittest.mock.call(source['volume_name'])
        ]
        mock_get_backend.assert_has_calls(expected_calls)

        # Construct expected body
        expected_body = {
            "clone": {
                "is_flexclone": True,
                "source": {
                    "storage_unit": {
                        "name": source_backend_name,
                    },
                    "snapshot": {
                        "name": source['name'],
                    },
                },
                "split_initiated": False
            },
            "name": dest_backend_name,
        }

        # Assert send_request called with correct parameters
        mock_send_request.assert_called_once_with(
            "/storage/storage-units/",
            'post',
            body=expected_body
        )

    @patch.object(RestClientASAr2, 'send_request')
    @patch.object(RestClientASAr2, '_get_backend_storage_unit')
    def test_create_volume_from_snapshot_without_snapshot_name(
            self, mock_get_backend, mock_send_request):
        """Clone without a snapshot name; ONTAP creates it."""
        source = {
            'volume_name': 'source_vol',
        }
        volume = {
            'name': 'dest_vol'
        }
        source_backend_name = 'backend_source_vol'
        dest_backend_name = 'backend_dest_vol'
        mock_get_backend.side_effect = [dest_backend_name, source_backend_name]

        self.client.create_volume_from_snapshot(source, volume)

        expected_body = {
            "clone": {
                "is_flexclone": True,
                "source": {
                    "storage_unit": {
                        "name": source_backend_name,
                    },
                },
                "split_initiated": False
            },
            "name": dest_backend_name,
        }
        mock_send_request.assert_called_once_with(
            "/storage/storage-units/",
            'post',
            body=expected_body
        )

    @patch.object(RestClientASAr2, '_get_storage_unit_uuid')
    @patch.object(RestClientASAr2, 'send_request')
    def test_restore_snapshot_success(self, mock_send_request,
                                      mock_get_su_uuid):
        mock_get_su_uuid.return_value = 'su-uuid'
        snapshot_name = "snap1"

        self.client.restore_snapshot(fake_client.STORAGE_UNIT,
                                     snapshot_name)
        mock_get_su_uuid.assert_called_once_with(
            fake_client.ONTAP_STORAGE_UNIT)

        body = {
            "restore_to": {
                "snapshot": {
                    "name": snapshot_name
                }
            }
        }

        mock_send_request.assert_called_once_with(
            f'storage/storage-units/{mock_get_su_uuid.return_value}',
            'patch', body=body, wait_on_accepted=True
        )

    @patch.object(RestClientASAr2, 'send_request')
    def test_volume_clone_split_start(self, mock_send_request):
        clone_volume_uuid = 'uuid-1234-5678'
        self.client.volume_clone_split_start(clone_volume_uuid)
        expected_url = f'/storage/storage-units/{clone_volume_uuid}'
        expected_method = 'patch'
        expected_body = {
            "clone": {
                "split_initiated": True
            }
        }
        mock_send_request.assert_called_once_with(
            expected_url,
            expected_method,
            body=expected_body,
            wait_on_accepted=False
        )

    @patch.object(RestClientASAr2, 'send_request')
    def test_get_storage_unit_uuid_success(self, mock_send_request):
        mock_send_request.return_value = {'records': [{'uuid': 'uuid-123'}]}
        result = self.client._get_storage_unit_uuid('test_name')
        self.assertEqual(result, 'uuid-123')
        mock_send_request.assert_called_once_with(
            '/storage/storage-units/', 'get',
            query={'name': 'test_name', 'fields': 'uuid'}
        )

    @patch.object(RestClientASAr2, 'send_request')
    def test_get_storage_unit_uuid_not_found(self, mock_send_request):
        # Mock send_request to return zero records
        mock_send_request.return_value = {
            'records': []
        }

        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client._get_storage_unit_uuid,
                          fake_client.STORAGE_UNIT)

    @patch.object(RestClientASAr2, 'send_request')
    def test_get_storage_unit_uuid_multiple_records(self, mock_send_request):
        # Mock send_request to return multiple records
        mock_send_request.return_value = {
            'records': [{'uuid': 'uuid1'}, {'uuid': 'uuid2'}]
        }

        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client._get_storage_unit_uuid,
                          fake_client.STORAGE_UNIT)

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.time.sleep')
    def test_wait_for_split_completes_after_split_starts(self, mock_sleep):
        su_uuid = 'fake-uuid'
        responses = [{'clone': {'split_initiated': False}},
                     {'clone': {'split_initiated': True}},
                     {'clone': {'split_initiated': False}}]
        self.client.send_request = mock.Mock(side_effect=responses)
        result = self.client.wait_for_split_to_complete(
            su_uuid,
            wait_interval=10,
            require_split_start=True,
        )
        self.assertIsNone(result)
        self.client.send_request.assert_called_with(
            f'/storage/storage-units/{su_uuid}',
            'get', query={'fields': 'clone.split_initiated'}
        )
        self.assertEqual(self.client.send_request.call_count, 3)
        mock_sleep.assert_has_calls([mock.call(5), mock.call(5)])

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.time.sleep')
    def test_wait_for_split_retries_when_split_initiated(self, mock_sleep):
        su_uuid = 'fake-uuid'
        # Simulate split_initiated True for first call, then False
        responses = [{'clone': {'split_initiated': True}},
                     {'clone': {'split_initiated': False}}]
        self.client.send_request = mock.Mock(side_effect=responses)
        result = self.client.wait_for_split_to_complete(su_uuid,
                                                        wait_interval=10)
        self.assertIsNone(result)
        self.assertEqual(self.client.send_request.call_count, 2)
        mock_sleep.assert_called_once_with(5)

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.time.sleep')
    def test_wait_for_split_raises_when_retries_exhausted(self, mock_sleep):
        su_uuid = 'fake-uuid'
        self.client.send_request = mock.Mock(
            return_value={'clone': {'split_initiated': True}}
        )
        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.wait_for_split_to_complete,
                          su_uuid, wait_interval=5)
        mock_sleep.assert_called_once_with(5)

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.time.sleep')
    def test_wait_for_split_raises_when_split_never_starts(self,
                                                           mock_sleep):
        su_uuid = 'fake-uuid'
        self.client.send_request = mock.Mock(
            return_value={'clone': {'split_initiated': False}}
        )
        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.wait_for_split_to_complete,
                          su_uuid, wait_interval=5,
                          require_split_start=True)
        mock_sleep.assert_called_once_with(5)

    def test_wait_for_split_returns_when_split_not_running(self):
        su_uuid = 'fake-uuid'
        self.client.send_request = mock.Mock(
            return_value={'clone': {'split_initiated': False}}
        )
        result = self.client.wait_for_split_to_complete(su_uuid,
                                                        wait_interval=10)
        self.assertIsNone(result)
        self.assertEqual(self.client.send_request.call_count, 1)

    @patch('cinder.volume.drivers.netapp.dataontap.client.'
           'client_cmode_rest_asar2.time.sleep')
    def test_wait_for_split_uses_adaptive_polling_intervals(self, mock_sleep):
        su_uuid = 'fake-uuid'
        responses = ([{'clone': {'split_initiated': True}}] * 5 +
                     [{'clone': {'split_initiated': False}}])
        self.client.send_request = mock.Mock(side_effect=responses)

        result = self.client.wait_for_split_to_complete(
            su_uuid,
            wait_interval=120,
        )

        self.assertIsNone(result)
        self.assertEqual(self.client.send_request.call_count, 6)
        mock_sleep.assert_has_calls([
            mock.call(5),
            mock.call(10),
            mock.call(10),
            mock.call(10),
            mock.call(10),
        ])

    @ddt.data(('lun', '/storage/luns'),
              ('namespace', '/storage/namespaces'))
    @ddt.unpack
    def test_mark_storage_unit_for_deletion(self, unit_type, endpoint):
        self.client.send_request = mock.Mock()

        self.client.mark_storage_unit_for_deletion(
            'volume_1', unit_type, su_uuid=self.su_uuid)

        # The storage unit endpoint rejects a new name, so the rename has
        # to go through the protocol endpoint.
        self.client.send_request.assert_called_once_with(
            f'{endpoint}/{self.su_uuid}', 'patch',
            body={'name': client_cmode_rest_asar2.DELETED_PREFIX
                  + 'volume_1'})

    def test_mark_storage_unit_for_deletion_already_marked(self):
        self.client.send_request = mock.Mock()

        self.client.mark_storage_unit_for_deletion(
            client_cmode_rest_asar2.DELETED_PREFIX + 'volume_1', 'lun')

        self.client.send_request.assert_not_called()

    def test_mark_storage_unit_for_deletion_unknown_type(self):
        self.client.send_request = mock.Mock()

        self.assertRaises(netapp_utils.NetAppDriverException,
                          self.client.mark_storage_unit_for_deletion,
                          'volume_1', 'flexvol')

        self.client.send_request.assert_not_called()

    @patch.object(RestClientASAr2, '_get_snapshot_uuid')
    def test_mark_snapshot_for_deletion(self, mock_get_snapshot_uuid):
        mock_get_snapshot_uuid.return_value = 'snap-uuid'
        self.client.send_request = mock.Mock()

        self.client.mark_snapshot_for_deletion('volume_1', 'snap1',
                                               su_uuid=self.su_uuid)

        self.client.send_request.assert_called_once_with(
            f'/storage/storage-units/{self.su_uuid}/snapshots/snap-uuid',
            'patch',
            body={'name': client_cmode_rest_asar2.DELETED_PREFIX + 'snap1'})

    @patch.object(RestClientASAr2, '_get_snapshot_uuid')
    def test_mark_snapshot_for_deletion_snapshot_gone(
            self, mock_get_snapshot_uuid):
        mock_get_snapshot_uuid.return_value = None
        self.client.send_request = mock.Mock()

        self.client.mark_snapshot_for_deletion('volume_1', 'snap1',
                                               su_uuid=self.su_uuid)

        self.client.send_request.assert_not_called()

    def test_mark_snapshot_for_deletion_already_marked(self):
        self.client.send_request = mock.Mock()

        self.client.mark_snapshot_for_deletion(
            'volume_1', client_cmode_rest_asar2.DELETED_PREFIX + 'snap1')

        self.client.send_request.assert_not_called()

    def test_get_snapshots_marked_for_deletion(self):
        prefix = client_cmode_rest_asar2.DELETED_PREFIX
        self.client.get_records = mock.Mock(return_value={
            'records': [
                {'name': prefix + 'snap1', 'uuid': 'snap-uuid-1',
                 'storage_unit': {'name': 'volume_1', 'uuid': 'su-1'}},
            ],
        })

        snapshots = self.client.get_snapshots_marked_for_deletion()

        self.client.get_records.assert_called_once_with(
            client_cmode_rest_asar2.ALL_STORAGE_UNIT_SNAPSHOTS,
            query={
                'name': f'{prefix}*',
                'svm.name': self.client.vserver,
                'fields': 'name,uuid,storage_unit.name,storage_unit.uuid',
            })
        self.assertEqual([{'name': prefix + 'snap1',
                           'uuid': 'snap-uuid-1',
                           'storage_unit_name': 'volume_1',
                           'storage_unit_uuid': 'su-1'}], snapshots)

    def test_get_snapshots_marked_for_deletion_skips_unresolved_unit(self):
        prefix = client_cmode_rest_asar2.DELETED_PREFIX
        self.client.get_records = mock.Mock(return_value={
            'records': [{'name': prefix + 'snap1', 'uuid': 'snap-uuid-1'}],
        })

        self.assertEqual([], self.client.get_snapshots_marked_for_deletion())

    def test_get_storage_units_marked_for_deletion(self):
        prefix = client_cmode_rest_asar2.DELETED_PREFIX
        self.client.get_records = mock.Mock(return_value={
            'records': [
                {'name': prefix + 'volume_1', 'uuid': 'su-1', 'type': 'lun'},
                {'name': prefix + 'volume_2', 'type': 'lun'},
            ],
        })

        storage_units = self.client.get_storage_units_marked_for_deletion()

        # A record without a UUID cannot be acted on and is dropped.
        self.assertEqual([{'name': prefix + 'volume_1',
                           'uuid': 'su-1',
                           'type': 'lun'}], storage_units)

    def test_delete_marked_snapshot_starts_splits_when_delete_fails(self):
        prefix = client_cmode_rest_asar2.DELETED_PREFIX
        error = netapp_api.NaApiError('Snapshot not expired or is locked')
        error.code = netapp_api.ESNAPSHOT_EXPIRED_OR_LOCK
        mock_send_request = self.mock_object(
            self.client, 'send_request', mock.Mock(side_effect=error))
        mock_get_clones = self.mock_object(
            self.client, '_get_clone_uuids',
            mock.Mock(return_value=['clone-1', 'clone-2']))
        self.client.volume_clone_split_start = mock.Mock()
        snapshot = {
            'name': prefix + 'snap1',
            'uuid': 'snap-uuid-1',
            'storage_unit_name': 'volume_1',
            'storage_unit_uuid': 'su-1',
        }

        self.client._delete_marked_snapshot(snapshot)

        mock_send_request.assert_called_once_with(
            f'storage/storage-units/su-1/snapshots?name={prefix}snap1',
            'delete')
        mock_get_clones.assert_called_once_with(
            storage_unit_name='volume_1', snapshot_name='snap1')
        self.client.volume_clone_split_start.assert_has_calls(
            [mock.call('clone-1'), mock.call('clone-2')], any_order=True)

    def test_delete_marked_snapshot_deletes_when_no_clones(self):
        prefix = client_cmode_rest_asar2.DELETED_PREFIX
        mock_send_request = self.mock_object(self.client, 'send_request')
        self.client.volume_clone_split_start = mock.Mock()
        snapshot = {
            'name': prefix + 'snap1',
            'uuid': 'snap-uuid-1',
            'storage_unit_name': 'volume_1',
            'storage_unit_uuid': 'su-1',
        }

        self.client._delete_marked_snapshot(snapshot)

        self.client.volume_clone_split_start.assert_not_called()
        mock_send_request.assert_called_once_with(
            f'storage/storage-units/su-1/snapshots?name={prefix}snap1',
            'delete')

    def test_delete_resources_marked_for_deletion(self):
        prefix = client_cmode_rest_asar2.DELETED_PREFIX
        self.client.get_snapshots_marked_for_deletion = mock.Mock(
            return_value=[{'name': prefix + 'snap1',
                           'uuid': 'snap-uuid-1',
                           'storage_unit_name': 'volume_1',
                           'storage_unit_uuid': 'su-1'}])
        self.client.get_storage_units_marked_for_deletion = mock.Mock(
            return_value=[{'name': prefix + 'volume_2',
                           'uuid': 'su-2',
                           'type': 'lun'}])
        mock_delete_snap = self.mock_object(
            self.client, '_delete_marked_snapshot')
        mock_delete_unit = self.mock_object(
            self.client, '_delete_marked_storage_unit')

        self.client.delete_resources_marked_for_deletion()

        mock_delete_snap.assert_called_once_with(
            {'name': prefix + 'snap1',
             'uuid': 'snap-uuid-1',
             'storage_unit_name': 'volume_1',
             'storage_unit_uuid': 'su-1'})
        mock_delete_unit.assert_called_once_with({'name': prefix + 'volume_2',
                                                  'uuid': 'su-2',
                                                  'type': 'lun'})

    def test_delete_resources_marked_for_deletion_continues_on_error(self):
        prefix = client_cmode_rest_asar2.DELETED_PREFIX
        self.client.get_snapshots_marked_for_deletion = mock.Mock(
            return_value=[
                {'name': prefix + 'snap1', 'uuid': 'snap-uuid-1',
                 'storage_unit_name': 'volume_1',
                 'storage_unit_uuid': 'su-1'},
                {'name': prefix + 'snap2', 'uuid': 'snap-uuid-2',
                 'storage_unit_name': 'volume_2',
                 'storage_unit_uuid': 'su-2'},
            ])
        self.client.get_storage_units_marked_for_deletion = mock.Mock(
            return_value=[])
        mock_delete_snap = self.mock_object(
            self.client, '_delete_marked_snapshot',
            mock.Mock(side_effect=[netapp_api.NaApiError(), None]))

        self.client.delete_resources_marked_for_deletion()

        # A snapshot that cannot be deleted must not stop the ones queued
        # behind it; it is retried on the next run.
        self.assertEqual(2, mock_delete_snap.call_count)
