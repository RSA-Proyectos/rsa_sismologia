clc; clear;
% Configuración de la ruta base
ruta_base = 'D:\AreaTrabajo\Acel-RegXEst';
ruta_ejecutable = 'D:\AreaTrabajo\Acel-RegXEst\KW2ASC32.EXE';
catalogo_file = 'D:\Dia\Acel-RSA\CatalogosRSA.xlsx';
% Ruta del archivo de registro de resultados
archivoExcel = 'D:\Dia\Acel-RSA\diccionario_estaciones.xlsx';

% Obtener la lista de estaciones
estaciones = dir(ruta_base);
estaciones = estaciones([estaciones.isdir]); % Solo directorios
estaciones = estaciones(~ismember({estaciones.name}, {'.', '..'})); % Quitar '.' y '..'


% Verificar si el archivo Excel existe
if ~isfile(archivoExcel)
    encabezados = {'Directorio', 'Número de serie', 'Modelo', 'ID de estación', 'Comentario'};

    % Escribir encabezados en la primera fila del Excel
    writecell(encabezados, archivoExcel, 'Sheet', 'Eventos', 'Range', 'A1');
end

% Obtener la última fila con datos en el archivo Excel
[~,~,raw] = xlsread(archivoExcel, 'Eventos'); 
ultimaFila = size(raw, 1) + 1;

% Matriz para almacenar los datos
registroEventos = {};
% Recorrer cada estación
eventos_procesados = {};
eventos_no_ubicados = {};

for i = 1:length(estaciones)
    ruta_estacion = fullfile(ruta_base, estaciones(i).name);
    direstacion = sprintf('%s',estaciones(i).name);
    % Obtener los años dentro de cada estación
    anios = dir(ruta_estacion);
    anios = anios([anios.isdir]); % Solo directorios
    anios = anios(~ismember({anios.name}, {'.', '..'})); % Quitar '.' y '..'

    for j = 1:length(anios)
        ruta_anio = fullfile(ruta_estacion, anios(j).name);
        archivos_evt = dir(fullfile(ruta_anio, '*.EVT'));

        for k = 1:length(archivos_evt)
            archivo_evt = fullfile(ruta_anio, archivos_evt(k).name);
            %Antes de Generar archivos y leer datos defino referencias a buscar
            % en el archivo HDR y pongo en blanco variables de resultados
            %TEXTOS A BUSCAR EN ARCHIVO HDR
            textoBuscadoN0 = 'Comment:';
            serialNumber= ''; %#ok<NASGU>
            model = ''; %#ok<NASGU>
            stationID = ''; %#ok<NASGU>
            comment = '';

            % Ejecutar KW2ASC32.EXE para generar archivo HDR
            comando = sprintf('%s %s -H', ruta_ejecutable, archivo_evt);
            [status, cmdout] = system(comando);
            
            % LEER DTOS DE ARCHIVO .HDR
            
            %  LECTURA DE DATOS DEL EQUIPO Y EVENTO******
            %  Ruta del archivo HDR
            hdrFile = strrep(archivo_evt, '.EVT', '.HDR');

            % Verificar si el archivo existe
            if exist(hdrFile, 'file')
                % Abrir archivo en modo lectura
                fid = fopen(hdrFile, 'r');
                % Leer todas las líneas
                lines = textscan(fid, '%s', 'Delimiter', '\n');
                fclose(fid);
                % Convertir a un array de celdas
                lines = lines{1};
                % Buscamos textos en primeras filas
                % Extraer los datos usando expresiones regulares
                fila3=char(lines{3});
                fila4=char(lines{4});
                serialNumber=fila3(end-3:end);
                model=fila4(1:6);
                cini=strfind(fila4,'Stn: ');
                cfin=strfind(fila4,'Site:');
                stationID=fila4(cini+5:cfin-1);
                
                %Busqueda general
                
                % Iterar sobre las líneas del arreglo
                for m = 1:length(lines)
                    % Busco si en una linea esta el tecto buscado N0
                    if contains(lines{m}, textoBuscadoN0)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontradoN0 = strrep(lines{m}, textoBuscadoN0, '');
                        valorEncontradoN0 = strtrim(valorEncontradoN0); % Eliminar espacios en blanco
                        comment=valorEncontradoN0; % Fecha y Hora de Inicio del registro 
                        break; % Salir del bucle una vez encontrado
                    end
                end
                %PREPARO INFORMACIÓN PARA GUARDAR
                % Guardo datos en una matriz
                datosRegistro = {direstacion, serialNumber, model, stationID, comment};
                registroEventos = [registroEventos; datosRegistro];
            
                %ELIMINO ARCHIVOS GENERADOS
                %Borro archivos temporales
                hdrFile = strrep(archivo_evt, '.EVT', '.HDR');
                shdfile = strrep(archivo_evt, '.EVT', '.SHD');
                CC1file = strrep(archivo_evt, '.EVT', '.001');
                CC2file = strrep(archivo_evt, '.EVT', '.002');
                CC3file = strrep(archivo_evt, '.EVT', '.003');
                command = ['Del ' hdrFile];
                status1= system(command);
                command = ['Del ' shdfile];
                status2 = system(command);
                command = ['Del ' CC1file];
                status3 = system(command);
                command = ['Del ' CC2file];
                status4 = system(command);
                command = ['Del ' CC3file];
                status5 = system(command);
            end
        end
    end
end

% Escribir la matriz completa en Excel
writecell(registroEventos, archivoExcel, 'Sheet', 'Eventos', 'Range', ['A' num2str(ultimaFila)]);

% Mostrar resumen
fprintf('Eventos procesados: %d\n', size(eventos_procesados, 1));
fprintf('Eventos no ubicados: %d\n', size(eventos_no_ubicados, 1));
